-- Defense in depth for dated financial records. Existing historical rows are
-- readable but cannot be inserted, edited, moved, or deleted once closed.
create or replace function public.guard_dated_financial_period()
returns trigger language plpgsql set search_path = pg_catalog, public as $$
declare
  current_period date := date_trunc('month', clock_timestamp() at time zone 'America/Sao_Paulo')::date;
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
revoke all on function public.guard_dated_financial_period() from public, anon, authenticated;

create trigger guard_personal_expense_period before insert or update or delete on public.personal_expense_transactions
  for each row execute function public.guard_dated_financial_period();
create trigger guard_personal_income_period before insert or update or delete on public.personal_income_transactions
  for each row execute function public.guard_dated_financial_period();
create trigger guard_family_movement_period before insert or update or delete on public.family_financial_movements
  for each row execute function public.guard_dated_financial_period();
create trigger guard_personal_family_transfer_period before insert or update or delete on public.personal_family_transfers
  for each row execute function public.guard_dated_financial_period();

create trigger guard_personal_entry_period before insert or update or delete on public.personal_financial_entries
  for each row execute function public.guard_budget_period();
create trigger guard_goal_deposit_period before insert or update or delete on public.goal_deposits
  for each row execute function public.guard_budget_period();
