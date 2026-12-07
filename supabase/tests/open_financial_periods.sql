-- Run only on the isolated local Supabase. All synthetic fixtures roll back.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_open_family','QA','qa_open_invite');
insert into public.profiles(user_id,email,name,family_id) values ('qa_open_user','qa_open@example.invalid','QA','qa_open_family');
insert into public.family_memberships(family_id,user_id,role) values ('qa_open_family','qa_open_user','owner');
insert into public.personal_financial_items(item_id,family_id,owner_user_id,kind,name) values ('qa_open_item','qa_open_family','qa_open_user','income','QA');
insert into public.goals(goal_id,family_id,name,icon) values ('qa_open_goal','qa_open_family','QA','tag');
set local role service_role;
insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,occurred_on,amount,description,idempotency_key)
values ('qa_open_income','qa_open_family','qa_open_user',(now() at time zone 'America/Sao_Paulo')::date,10,'QA','qa_open_income');
insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,total_amount,personal_amount,family_amount,idempotency_key)
values ('qa_open_expense','qa_open_family','qa_open_user','personal','QA',(now() at time zone 'America/Sao_Paulo')::date,10,10,0,'qa_open_expense');
insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,description,idempotency_key)
values ('qa_open_movement','qa_open_family','qa_open_user','direct_family_expense',10,(now() at time zone 'America/Sao_Paulo')::date,'QA','qa_open_movement');
insert into public.personal_family_transfers(transfer_id,family_id,owner_user_id,direction,amount,occurred_on,description,family_movement_id,idempotency_key)
values ('qa_open_transfer','qa_open_family','qa_open_user','personal_to_family',10,(now() at time zone 'America/Sao_Paulo')::date,'QA','qa_open_movement','qa_open_transfer');
insert into public.personal_financial_entries(item_id,family_id,owner_user_id,year,month,value)
values ('qa_open_item','qa_open_family','qa_open_user',extract(year from now() at time zone 'America/Sao_Paulo')::int,extract(month from now() at time zone 'America/Sao_Paulo')::int,10);
insert into public.goal_deposits(goal_id,year,month,amount)
values ('qa_open_goal',extract(year from now() at time zone 'America/Sao_Paulo')::int,extract(month from now() at time zone 'America/Sao_Paulo')::int,10);
update public.personal_income_transactions set amount=11 where transaction_id='qa_open_income';
delete from public.personal_income_transactions where transaction_id='qa_open_income';
-- Exercise deferred commit guards before rolling back the synthetic fixtures.
set constraints all immediate;
rollback;
