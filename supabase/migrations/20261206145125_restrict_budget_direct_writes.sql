-- Family budget mutations must go through the backend's authorization checks.
-- Preserve family-scoped reads; service_role retains its existing privileges.
revoke insert, update, delete, truncate, references, trigger
  on public.entries, public.bill_payments from public, anon, authenticated;

drop policy if exists entries_by_family on public.entries;
create policy entries_by_family on public.entries
  for select to authenticated
  using (family_id = public.current_family_id());

drop policy if exists bill_payments_by_family on public.bill_payments;
create policy bill_payments_by_family on public.bill_payments
  for select to authenticated
  using (family_id = public.current_family_id());

-- Check both sides of an UPDATE: moving a row to an open period must not
-- make the original closed-period record editable. The trigger also applies
-- to service_role, so API checks alone cannot bypass this guard.
create or replace function public.guard_budget_period()
returns trigger language plpgsql set search_path = pg_catalog, public as $$
declare
  current_period date := date_trunc('month', clock_timestamp() at time zone 'America/Sao_Paulo')::date;
begin
  if tg_op <> 'INSERT' and make_date(old.year, old.month, 1) < current_period then
    raise exception 'O mês está encerrado e não pode ser alterado.' using errcode = '23514';
  end if;
  if tg_op <> 'DELETE' and make_date(new.year, new.month, 1) < current_period then
    raise exception 'O mês está encerrado e não pode ser alterado.' using errcode = '23514';
  end if;
  if tg_op = 'DELETE' then return old; end if;
  return new;
end $$;

revoke all on function public.guard_budget_period() from public, anon, authenticated;
drop trigger if exists guard_entries_period on public.entries;
create trigger guard_entries_period before insert or update or delete on public.entries
  for each row execute function public.guard_budget_period();
drop trigger if exists guard_bill_payments_period on public.bill_payments;
create trigger guard_bill_payments_period before insert or update or delete on public.bill_payments
  for each row execute function public.guard_budget_period();
