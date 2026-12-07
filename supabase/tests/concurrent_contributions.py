"""Exercise two real sessions on the local Supabase only, with disposable fixtures."""
import concurrent.futures
import subprocess
import sys
import time

CONTAINER = sys.argv[1] if len(sys.argv) > 1 else "supabase_db_crm-local-homologation"
CID = "00000000-0000-4000-8000-000000009999"


def sql(query):
    result = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-Atq"],
        input=query, text=True, capture_output=True, timeout=30,
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout.strip()


setup = f"""
begin;
insert into public.families(family_id,name,invite_code) values('qa_concurrency','QA','qa_concurrency');
insert into public.profiles(user_id,email,name,family_id) values
 ('qa_concurrency_owner','qa_concurrency_owner@example.invalid','QA','qa_concurrency'),
 ('qa_concurrency_member','qa_concurrency_member@example.invalid','QA','qa_concurrency');
insert into public.family_memberships(family_id,user_id,role) values
 ('qa_concurrency','qa_concurrency_owner','owner'),('qa_concurrency','qa_concurrency_member','member');
insert into public.pending_family_contributions(contribution_id,family_id,contributor_id,amount,requested_on,description,idempotency_key)
values('{CID}','qa_concurrency','qa_concurrency_member',50,'2020-01-01','QA','qa_concurrency');
commit;
"""
cleanup = """
begin;
set local session_replication_role=replica;
delete from public.contribution_audit where family_id='qa_concurrency';
delete from public.contribution_request_audit where family_id='qa_concurrency';
delete from public.contribution_events where family_id='qa_concurrency';
delete from public.pending_family_contributions where family_id='qa_concurrency';
delete from public.personal_family_transfers where family_id='qa_concurrency';
delete from public.family_financial_movements where family_id='qa_concurrency';
delete from public.family_memberships where family_id='qa_concurrency';
delete from public.profiles where user_id in ('qa_concurrency_owner','qa_concurrency_member');
delete from public.families where family_id='qa_concurrency';
commit;
"""

if sql("select count(*) from public.families where family_id='qa_concurrency';") != "0":
    raise RuntimeError("Test fixture already exists; refusing to modify it")
sql(setup)
try:
    def decide(hold):
        started = time.monotonic()
        result = sql(f"begin; set local role service_role; select (public.decide_family_contribution('qa_concurrency','qa_concurrency_owner','{CID}','confirmed',null)).status; select pg_sleep({hold}); commit;")
        return result, time.monotonic() - started
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(decide, 2)
        time.sleep(0.25)
        second = pool.submit(decide, 0)
        first_result, _ = first.result()
        second_result, second_duration = second.result()
        assert first_result == "confirmed"
        assert second_result == "confirmed"
        assert second_duration > 1.0, "second confirmation did not wait on the locked row"
    result = sql("""select (select count(*) from public.pending_family_contributions where family_id='qa_concurrency' and status='confirmed') || ',' ||
      (select count(*) from public.personal_family_transfers where family_id='qa_concurrency') || ',' ||
      (select count(*) from public.family_financial_movements where family_id='qa_concurrency') || ',' ||
      (select count(*) from public.contribution_events where family_id='qa_concurrency' and event_type='confirmed');""")
    assert result == "1,1,1,1", result
    print("PASS: two concurrent confirmations produced one contribution, transfer, movement and confirmation event")
finally:
    sql(cleanup)
