-- Synthetic local fixture; all changes are rolled back.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_cascade_family','QA','qa_cascade_family');
insert into public.profiles(user_id,email,name,family_id) values ('qa_cascade_user','qa_cascade@example.invalid','QA','qa_cascade_family');
insert into public.family_memberships(family_id,user_id,role) values ('qa_cascade_family','qa_cascade_user','owner');
insert into public.categories(category_id,family_id,kind,name,icon) values ('qa_cascade_category','qa_cascade_family','fixed','QA','tag');
insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,category_id,occurred_on,amount,description,idempotency_key)
values ('qa_cascade_income','qa_cascade_family','qa_cascade_user','qa_cascade_category',(clock_timestamp() at time zone 'America/Sao_Paulo')::date,10,'QA','qa_cascade_income');
insert into public.personal_financial_items(item_id,family_id,owner_user_id,kind,name) values ('qa_cascade_item','qa_cascade_family','qa_cascade_user','income','QA');
insert into public.personal_financial_entries(item_id,family_id,owner_user_id,year,month,value)
values ('qa_cascade_item','qa_cascade_family','qa_cascade_user',extract(year from now() at time zone 'America/Sao_Paulo')::int,extract(month from now() at time zone 'America/Sao_Paulo')::int,10);
insert into public.goals(goal_id,family_id,name,icon) values ('qa_cascade_goal','qa_cascade_family','QA','tag');
insert into public.goal_deposits(goal_id,year,month,amount)
values ('qa_cascade_goal',extract(year from now() at time zone 'America/Sao_Paulo')::int,extract(month from now() at time zone 'America/Sao_Paulo')::int,10);
set local role service_role;
do $$
begin
  begin
    delete from public.categories where category_id='qa_cascade_category';
    raise exception 'category deletion unexpectedly succeeded';
  exception when foreign_key_violation then null; end;
  begin
    delete from public.family_memberships where family_id='qa_cascade_family' and user_id='qa_cascade_user';
    raise exception 'membership deletion unexpectedly succeeded';
  exception when foreign_key_violation then null; end;
  begin
    delete from public.profiles where user_id='qa_cascade_user';
    raise exception 'profile deletion unexpectedly succeeded';
  exception when foreign_key_violation then null; end;
  begin
    delete from public.families where family_id='qa_cascade_family';
    raise exception 'family deletion unexpectedly succeeded';
  exception when foreign_key_violation then null; end;
  begin
    delete from public.personal_financial_items where item_id='qa_cascade_item';
    raise exception 'personal item deletion unexpectedly succeeded';
  exception when foreign_key_violation then null; end;
  begin
    delete from public.goals where goal_id='qa_cascade_goal';
    raise exception 'goal deletion unexpectedly succeeded';
  exception when foreign_key_violation then null; end;
  if not exists(select 1 from public.personal_income_transactions where transaction_id='qa_cascade_income' and category_id='qa_cascade_category') then
    raise exception 'historical income was altered';
  end if;
end $$;
set constraints all immediate;
rollback;
