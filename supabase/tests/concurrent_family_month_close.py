"""Real two-session race checks for family month close on a local Docker stack."""
from __future__ import annotations

import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone


CONTAINER = sys.argv[1] if len(sys.argv) > 1 else "supabase_db_crm-local-homologation"
YEAR_MONTH = datetime.now(timezone(timedelta(hours=-3)))
YEAR, MONTH = YEAR_MONTH.year, YEAR_MONTH.month
PERIOD_KEY = YEAR * 100 + MONTH


def command(sql: str, *, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "postgres"],
        input=sql, text=True, capture_output=True, timeout=timeout, check=False,
    )


def require_success(result: subprocess.CompletedProcess[str], label: str) -> str:
    if result.returncode:
        raise AssertionError(f"{label} failed ({result.returncode}): {result.stderr}\n{result.stdout}")
    return result.stdout.strip()


def wait_until_lock_is_held(family_id: str) -> None:
    query = f"select count(*) from pg_locks where locktype='advisory' and classid=hashtext('{family_id}')::oid and objid={PERIOD_KEY}::oid and granted"
    for _ in range(50):
        if require_success(command(query), "checking advisory lock") == "1":
            return
        time.sleep(0.05)
    raise AssertionError("the competing transaction never acquired the family-period lock")


def start(sql: str) -> subprocess.Popen[str]:
    process = subprocess.Popen(
        ["docker", "exec", "-i", CONTAINER, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "postgres"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    assert process.stdin is not None
    process.stdin.write(sql)
    process.stdin.close()
    return process


def finish(process: subprocess.Popen[str], label: str) -> subprocess.CompletedProcess[str]:
    stdout = process.stdout.read() if process.stdout else ""
    stderr = process.stderr.read() if process.stderr else ""
    code = process.wait(timeout=20)
    result = subprocess.CompletedProcess(process.args, code, stdout, stderr)
    if code:
        raise AssertionError(f"{label} failed ({code}): {stderr}\n{stdout}")
    return result


def main() -> None:
    suffix = uuid.uuid4().hex[:10]
    write_first = f"qa_close_write_{suffix}"
    close_first = f"qa_close_first_{suffix}"
    family_ids = (write_first, close_first)
    profile_ids = (str(uuid.uuid4()), str(uuid.uuid4()))
    setup = [
        f"insert into public.families(family_id,name,invite_code) values ('{family_ids[0]}','QA','{family_ids[0]}'),('{family_ids[1]}','QA','{family_ids[1]}');",
        f"insert into public.profiles(user_id,email,name) values ('{profile_ids[0]}','{suffix}.owner@example.invalid','Owner'),('{profile_ids[1]}','{suffix}.member@example.invalid','Member');",
        f"insert into public.family_memberships(family_id,user_id,role) values ('{family_ids[0]}','{profile_ids[0]}','owner'),('{family_ids[1]}','{profile_ids[1]}','owner');",
    ]
    require_success(command("\n".join(setup)), "creating synthetic race fixtures")
    try:
        # Writer owns the period lock first; the close waits, then snapshots the committed row.
        writer_sql = f"begin; select pg_advisory_xact_lock(hashtext('{write_first}'),{PERIOD_KEY}); select pg_sleep(1.2); insert into public.entries(family_id,year,month,ref_type,ref_id,value) values ('{write_first}',{YEAR},{MONTH},'category','race-entry',44); commit;"
        writer = start(writer_sql)
        wait_until_lock_is_held(write_first)
        start_time = time.monotonic()
        close = command(f"select public.close_family_financial_period('{write_first}',{YEAR},{MONTH},'{profile_ids[0]}');", timeout=15)
        elapsed = time.monotonic() - start_time
        require_success(finish(writer, "writer transaction"), "writer transaction")
        close_result = require_success(close, "close waiting for writer")
        if elapsed < 0.4 or '"entry_count": 1' not in close_result:
            raise AssertionError(f"close did not wait and include the committed entry: elapsed={elapsed:.2f}s {close_result}")

        # The close owns the lock first; the following entry waits and is rejected.
        closer_sql = f"begin; select public.close_family_financial_period('{close_first}',{YEAR},{MONTH},'{profile_ids[1]}'); select pg_sleep(1.2); commit;"
        closer = start(closer_sql)
        wait_until_lock_is_held(close_first)
        start_time = time.monotonic()
        blocked_write = command(f"insert into public.entries(family_id,year,month,ref_type,ref_id,value) values ('{close_first}',{YEAR},{MONTH},'category','blocked-entry',99);", timeout=15)
        elapsed = time.monotonic() - start_time
        require_success(finish(closer, "closer transaction"), "closer transaction")
        blocked_message = blocked_write.stderr.lower()
        if blocked_write.returncode == 0 or elapsed < 0.4 or not any(token in blocked_message for token in ("fechamento", "financial_period_closed")):
            raise AssertionError(f"writer was not serialized and blocked after close: elapsed={elapsed:.2f}s {blocked_write.stderr}")
        print("2 real PostgreSQL concurrency races passed: write-before-close is included; close-before-write blocks the write.")
    finally:
        cleanup = f"begin; set local session_replication_role=replica; delete from public.entries where family_id in ('{write_first}','{close_first}'); delete from public.family_financial_period_closures where family_id in ('{write_first}','{close_first}'); delete from public.family_memberships where family_id in ('{write_first}','{close_first}'); delete from public.profiles where user_id in ('{profile_ids[0]}','{profile_ids[1]}'); delete from public.families where family_id in ('{write_first}','{close_first}'); commit;"
        require_success(command(cleanup), "removing synthetic concurrency fixtures")


if __name__ == "__main__":
    main()
