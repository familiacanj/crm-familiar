-- Preserve legacy rows while preventing new family-to-personal outflows and
-- reimbursements, including calls made with the backend service role.
create or replace function public.guard_legacy_family_outflows()
returns trigger language plpgsql set search_path = pg_catalog, public as $$
begin
  if tg_table_name = 'family_reimbursement_payments' then
    raise exception 'Reembolsos pelo caixa familiar não são permitidos.' using errcode = '23514';
  elsif tg_table_name = 'personal_family_transfers' then
    if new.direction = 'family_to_personal' then
      raise exception 'Transferências do caixa familiar para finanças pessoais não são permitidas.' using errcode = '23514';
    end if;
  elsif tg_table_name = 'family_financial_movements' then
    if new.kind = 'family_to_personal_transfer' then
      raise exception 'Transferências do caixa familiar para finanças pessoais não são permitidas.' using errcode = '23514';
    end if;
  end if;
  return new;
end $$;
revoke all on function public.guard_legacy_family_outflows() from public, anon, authenticated;

create trigger guard_reverse_transfer before insert on public.personal_family_transfers
  for each row execute function public.guard_legacy_family_outflows();
create trigger guard_reverse_movement before insert on public.family_financial_movements
  for each row execute function public.guard_legacy_family_outflows();
create trigger guard_reimbursement_payment before insert on public.family_reimbursement_payments
  for each row execute function public.guard_legacy_family_outflows();
