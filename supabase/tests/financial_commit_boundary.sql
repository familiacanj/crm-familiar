-- Isolated local database only. Override the guard's clock transactionally to
-- simulate month rollover without changing the host clock; rollback restores it.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_boundary_family','QA','qa_boundary_invite');
insert into public.profiles(user_id,email,name,family_id) values ('qa_boundary_user','qa_boundary@example.invalid','QA','qa_boundary_family');
insert into public.family_memberships(family_id,user_id,role) values ('qa_boundary_family','qa_boundary_user','owner');
insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,occurred_on,amount,description,idempotency_key)
values ('qa_boundary_income','qa_boundary_family','qa_boundary_user',(now() at time zone 'America/Sao_Paulo')::date,10,'QA','qa_boundary_income');
create or replace function public.guard_dated_financial_period()
returns trigger language plpgsql set search_path = pg_catalog, public as $$
declare
  current_period date := current_setting('qa.simulated_period')::date;
begin
  if tg_op <> 'INSERT' and old.occurred_on < current_period then
    raise exception 'O mês está encerrado e não pode ser alterado.' using errcode = '23514';
  end if;
  if tg_op <> 'DELETE' and new.occurred_on < current_period then
    raise exception 'O mês está encerrado e não pode ser alterado.' using errcode = '23514';
  end if;
  if tg_op = 'DELETE' then return old; end if;
  return new;
end $$;
select set_config('qa.simulated_period', ((date_trunc('month', now() at time zone 'America/Sao_Paulo') + interval '1 month')::date)::text, true);
do $$
begin
  begin
    set constraints commit_guard_personal_incomes immediate;
    raise exception 'commit guard did not reject the simulated month rollover';
  exception when check_violation then
    if sqlerrm not like 'O mês está encerrado%' then raise; end if;
  end;
end $$;
rollback;
