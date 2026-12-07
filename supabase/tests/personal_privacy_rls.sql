-- Synthetic users, families and data; run only on local Supabase. All writes roll back.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_priv_a','QA A','qa_priv_a'),('qa_priv_b','QA B','qa_priv_b');
insert into public.profiles(user_id,email,name,family_id) values
 ('00000000-0000-4000-8001-000000000001','qa_priv_owner@example.invalid','Owner','qa_priv_a'),
 ('00000000-0000-4000-8001-000000000002','qa_priv_adult@example.invalid','Adult','qa_priv_a'),
 ('00000000-0000-4000-8001-000000000003','qa_priv_guardian@example.invalid','Guardian','qa_priv_a'),
 ('00000000-0000-4000-8001-000000000004','qa_priv_minor@example.invalid','Minor','qa_priv_a'),
 ('00000000-0000-4000-8001-000000000005','qa_priv_other@example.invalid','Other','qa_priv_b'),
 ('00000000-0000-4000-8001-000000000006','qa_priv_expired@example.invalid','Adult former minor','qa_priv_a');
insert into public.profiles(user_id,email,name,family_id) values
 ('00000000-0000-4000-8001-000000000007','qa_priv_admin@example.invalid','Admin','qa_priv_a');
insert into public.family_memberships(family_id,user_id,role)
select family_id,user_id,case when user_id like '%000001' then 'owner' when user_id like '%000007' then 'admin' else 'member' end
from public.profiles where user_id like '00000000-0000-4000-8001-%';
insert into public.personal_financial_items(item_id,family_id,owner_user_id,kind,name)
select 'qa_priv_item_'||right(user_id,6),family_id,user_id,'income','QA' from public.profiles where user_id like '00000000-0000-4000-8001-%';
insert into public.personal_financial_entries(item_id,family_id,owner_user_id,year,month,value)
select item_id,family_id,owner_user_id,extract(year from now() at time zone 'America/Sao_Paulo')::int,extract(month from now() at time zone 'America/Sao_Paulo')::int,10
from public.personal_financial_items where item_id like 'qa_priv_item_%';
insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,total_amount,personal_amount,family_amount,idempotency_key)
select 'qa_priv_expense_'||right(user_id,6),family_id,user_id,'personal','QA',(now() at time zone 'America/Sao_Paulo')::date,10,10,0,'qa_priv_expense_'||right(user_id,6)
from public.profiles where user_id like '00000000-0000-4000-8001-%';
insert into public.family_minor_guardians(family_id,minor_user_id,guardian_user_id,granted_by_user_id,minor_birth_date) values
 ('qa_priv_a','00000000-0000-4000-8001-000000000004','00000000-0000-4000-8001-000000000003','00000000-0000-4000-8001-000000000001',current_date - interval '10 years'),
 ('qa_priv_a','00000000-0000-4000-8001-000000000006','00000000-0000-4000-8001-000000000003','00000000-0000-4000-8001-000000000001',current_date - interval '20 years');
insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,occurred_on,amount,description,idempotency_key)
select 'qa_priv_'||right(user_id,6), family_id,user_id,(now() at time zone 'America/Sao_Paulo')::date,10,'QA','qa_priv_'||right(user_id,6)
from public.profiles where user_id like '00000000-0000-4000-8001-%';
set local role authenticated;
do $$
declare u text; expected integer; actual integer; tbl text;
begin
  for u,expected in values
   ('00000000-0000-4000-8001-000000000001',1),
   ('00000000-0000-4000-8001-000000000002',1),
   ('00000000-0000-4000-8001-000000000003',2),
   ('00000000-0000-4000-8001-000000000004',1),
   ('00000000-0000-4000-8001-000000000005',1),
   ('00000000-0000-4000-8001-000000000006',1),
   ('00000000-0000-4000-8001-000000000007',1)
  loop
    perform set_config('request.jwt.claim.sub',u,true);
    select count(*) into actual from public.personal_income_transactions where transaction_id like 'qa_priv_%';
    if actual <> expected then raise exception 'privacy check failed for %, expected %, got %',u,expected,actual; end if;
    foreach tbl in array array['personal_expense_transactions','personal_financial_entries','personal_financial_items'] loop
      execute format('select count(*) from public.%I where family_id like ''qa_priv_%%''',tbl) into actual;
      if actual <> expected then raise exception 'privacy check failed for %, table %, expected %, got %',u,tbl,expected,actual; end if;
    end loop;
    begin
      update public.personal_financial_entries set value=999 where owner_user_id <> u and family_id='qa_priv_a';
      if found then raise exception 'user % changed another user planning entry',u; end if;
    exception when insufficient_privilege then null; end;
    if u='00000000-0000-4000-8001-000000000003' and exists (
      select 1 from public.personal_income_transactions where owner_user_id='00000000-0000-4000-8001-000000000006'
    ) then raise exception 'guardian access persisted after adulthood'; end if;
  end loop;
end $$;
-- A valid owner may use personal planning CRUD inside their own family only.
select set_config('request.jwt.claim.sub','00000000-0000-4000-8001-000000000005',true);
insert into public.personal_financial_items(item_id,family_id,owner_user_id,kind,name,default_value)
 values ('qa_priv_owned_crud','qa_priv_b','00000000-0000-4000-8001-000000000005','income','Own CRUD',10);
do $$ begin
 if not exists(select 1 from public.personal_financial_items where item_id='qa_priv_owned_crud') then raise exception 'owner insert/select denied'; end if;
end $$;
update public.personal_financial_items set default_value=20 where item_id='qa_priv_owned_crud';
insert into public.personal_financial_entries(item_id,family_id,owner_user_id,year,month,value)
 values ('qa_priv_owned_crud','qa_priv_b',auth.uid()::text,2026,12,20);
update public.personal_financial_entries set value=25 where item_id='qa_priv_owned_crud';
do $$ begin
 if not exists(select 1 from public.personal_financial_entries where item_id='qa_priv_owned_crud' and value=25) then raise exception 'owner entry update denied'; end if;
end $$;
delete from public.personal_financial_entries where item_id='qa_priv_owned_crud';
delete from public.personal_financial_items where item_id='qa_priv_owned_crud';
-- A user who belongs to family B cannot create or reassign personal rows into A.
do $$ begin
 begin
  insert into public.personal_financial_items(item_id,family_id,owner_user_id,kind,name)
   values ('qa_priv_cross_item','qa_priv_a',auth.uid()::text,'income','Cross family');
  raise exception 'cross-family item insert unexpectedly succeeded';
 exception when insufficient_privilege then null; end;
 begin
  update public.personal_financial_items set family_id='qa_priv_a' where item_id='qa_priv_item_000005';
  raise exception 'cross-family item reassignment unexpectedly succeeded';
 exception when insufficient_privilege then null; end;
 begin
  insert into public.personal_financial_entries(item_id,family_id,owner_user_id,year,month,value)
   values ('qa_priv_item_000001','qa_priv_a',auth.uid()::text,2026,12,99);
  raise exception 'cross-family planning entry insert unexpectedly succeeded';
 exception when insufficient_privilege then null; end;
 begin
  update public.personal_financial_entries set family_id='qa_priv_a' where item_id='qa_priv_item_000005';
  raise exception 'cross-family planning entry reassignment unexpectedly succeeded';
 exception when insufficient_privilege then null; end;
end $$;
rollback;
