-- Synthetic users, families and data; run only on local Supabase.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_priv_a','QA A','qa_priv_a'),('qa_priv_b','QA B','qa_priv_b');
insert into public.profiles(user_id,email,name,family_id) values
 ('00000000-0000-4000-8001-000000000001','qa_priv_owner@example.invalid','Owner','qa_priv_a'),
 ('00000000-0000-4000-8001-000000000002','qa_priv_adult@example.invalid','Adult','qa_priv_a'),
 ('00000000-0000-4000-8001-000000000003','qa_priv_guardian@example.invalid','Guardian','qa_priv_a'),
 ('00000000-0000-4000-8001-000000000004','qa_priv_minor@example.invalid','Minor','qa_priv_a'),
 ('00000000-0000-4000-8001-000000000005','qa_priv_other@example.invalid','Other','qa_priv_b'),
 ('00000000-0000-4000-8001-000000000006','qa_priv_expired@example.invalid','Adult former minor','qa_priv_a');
insert into public.family_memberships(family_id,user_id,role)
select family_id,user_id,case when user_id like '%000001' then 'owner' else 'member' end
from public.profiles where user_id like '00000000-0000-4000-8001-%';
insert into public.family_minor_guardians(family_id,minor_user_id,guardian_user_id,granted_by_user_id,minor_birth_date) values
 ('qa_priv_a','00000000-0000-4000-8001-000000000004','00000000-0000-4000-8001-000000000003','00000000-0000-4000-8001-000000000001',current_date - interval '10 years'),
 ('qa_priv_a','00000000-0000-4000-8001-000000000006','00000000-0000-4000-8001-000000000003','00000000-0000-4000-8001-000000000001',current_date - interval '20 years');
insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,occurred_on,amount,description,idempotency_key)
select 'qa_priv_'||right(user_id,6), family_id,user_id,(now() at time zone 'America/Sao_Paulo')::date,10,'QA','qa_priv_'||right(user_id,6)
from public.profiles where user_id like '00000000-0000-4000-8001-%';
set local role authenticated;
do $$
declare u text; expected integer; actual integer;
begin
  for u,expected in values
   ('00000000-0000-4000-8001-000000000001',1),
   ('00000000-0000-4000-8001-000000000002',1),
   ('00000000-0000-4000-8001-000000000003',2),
   ('00000000-0000-4000-8001-000000000004',1),
   ('00000000-0000-4000-8001-000000000005',1),
   ('00000000-0000-4000-8001-000000000006',1)
  loop
    perform set_config('request.jwt.claim.sub',u,true);
    select count(*) into actual from public.personal_income_transactions where transaction_id like 'qa_priv_%';
    if actual <> expected then raise exception 'privacy check failed for %, expected %, got %',u,expected,actual; end if;
    if u='00000000-0000-4000-8001-000000000003' and exists (
      select 1 from public.personal_income_transactions where owner_user_id='00000000-0000-4000-8001-000000000006'
    ) then raise exception 'guardian access persisted after adulthood'; end if;
  end loop;
end $$;
rollback;
