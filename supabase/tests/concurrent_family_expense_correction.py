"""Race an approval against a rejection using two local PostgreSQL sessions."""
from __future__ import annotations

import subprocess
import sys
import time
import uuid
from datetime import date


CONTAINER = sys.argv[1] if len(sys.argv) > 1 else "supabase_db_crm-local-homologation"
TODAY = date.today()
YEAR, MONTH = TODAY.year, TODAY.month


def command(sql: str, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "postgres"],
        input=sql, text=True, capture_output=True, timeout=timeout, check=False,
    )


def start(sql: str) -> subprocess.Popen[str]:
    process = subprocess.Popen(
        ["docker", "exec", "-i", CONTAINER, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "postgres"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    assert process.stdin is not None
    process.stdin.write(sql)
    process.stdin.close()
    return process


def finish(process: subprocess.Popen[str], timeout: float = 15) -> subprocess.CompletedProcess[str]:
    stdout = process.stdout.read() if process.stdout else ""
    stderr = process.stderr.read() if process.stderr else ""
    return subprocess.CompletedProcess(process.args, process.wait(timeout=timeout), stdout, stderr)


def main() -> None:
    suffix = uuid.uuid4().hex[:12]
    family = f"qa_correction_race_{suffix}"
    owner, member = str(uuid.uuid4()), str(uuid.uuid4())
    transaction, movement = f"qa_exp_{suffix}", f"qa_move_{suffix}"
    setup = f"""
    insert into public.families(family_id,name,invite_code) values('{family}','QA correction race','{family}');
    insert into public.profiles(user_id,email,name) values
      ('{owner}','{suffix}.owner@example.invalid','Owner'),('{member}','{suffix}.member@example.invalid','Member');
    insert into public.family_memberships(family_id,user_id,role) values
      ('{family}','{owner}','owner'),('{family}','{member}','member');
    insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,
      total_amount,personal_amount,family_amount,idempotency_key)
      values('{transaction}','{family}','{member}','mixed','QA private text',current_date,100,40,60,'{suffix}');
    insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,
      description,idempotency_key,source_personal_expense_id)
      values('{movement}','{family}','{member}','direct_family_expense',60,current_date,'QA family expense','{suffix}','{transaction}');
    select (public.request_family_expense_change('{family}','{member}','{transaction}',20,'QA correction request')->>'request_id');
    """
    created = command(setup)
    if created.returncode:
        raise AssertionError(f"synthetic setup failed: {created.stderr}")
    request_id = created.stdout.strip().splitlines()[-1]
    try:
        approve_sql = f"begin; set local role service_role; select (public.decide_family_expense_change('{family}','{owner}','{request_id}','approved',null)->>'status'); select pg_sleep(1.2); commit;"
        reject_sql = f"begin; set local role service_role; select (public.decide_family_expense_change('{family}','{owner}','{request_id}','rejected','Concurrent rejection')->>'status'); commit;"
        approver = start(approve_sql)
        time.sleep(0.2)
        rejecter = start(reject_sql)
        approved, rejected = finish(approver), finish(rejecter)
        if approved.returncode:
            raise AssertionError(f"first decision failed: {approved.stderr}")
        if rejected.returncode == 0 or "already_decided" not in rejected.stderr:
            raise AssertionError(f"second decision was not rejected as a duplicate: {rejected.stderr} {rejected.stdout}")
        verify = command(f"""
          select r.status || ',' || e.total_amount || ',' || e.personal_amount || ',' || e.family_amount || ',' || m.amount || ',' ||
          (select count(*) from public.family_financial_change_audit where request_id='{request_id}') || ',' ||
          (select count(*) from public.family_financial_change_events where request_id='{request_id}' and event_type in ('approved','rejected'))
          from public.family_financial_change_requests r
          join public.personal_expense_transactions e on e.transaction_id=r.transaction_id
          join public.family_financial_movements m on m.source_personal_expense_id=e.transaction_id
          where r.request_id='{request_id}';
        """)
        if verify.returncode or verify.stdout.strip() != "approved,100.00,80.00,20.00,20.00,2,1":
            raise AssertionError(f"decision was not atomic or produced duplicate effects: {verify.stderr} {verify.stdout}")
        print("PASS: concurrent approval/rejection serialized; one approval, one audit decision and one event; split remains 100 = 80 + 20.")
    finally:
        cleanup = f"""
        begin; set local session_replication_role=replica;
        delete from public.family_financial_change_events where request_id='{request_id}';
        delete from public.family_financial_change_audit where request_id='{request_id}';
        delete from public.family_financial_change_requests where request_id='{request_id}';
        delete from public.family_financial_movements where movement_id='{movement}';
        delete from public.personal_transaction_audit where transaction_id='{transaction}';
        delete from public.personal_expense_transactions where transaction_id='{transaction}';
        delete from public.family_memberships where family_id='{family}';
        delete from public.profiles where user_id in ('{owner}','{member}');
        delete from public.families where family_id='{family}'; commit;
        """
        cleanup_result = command(cleanup)
        if cleanup_result.returncode:
            raise AssertionError(f"synthetic cleanup failed: {cleanup_result.stderr}")


if __name__ == "__main__":
    main()
