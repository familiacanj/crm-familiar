-- Confirmed records and their linked effective ledger entries are immutable.
create or replace function public.guard_confirmed_contribution()
returns trigger language plpgsql security invoker set search_path=pg_catalog,public as $$
begin
  if tg_table_name='pending_family_contributions' then
    if old.status <> 'pending' then raise exception 'Contribuicao decidida nao pode ser alterada' using errcode='23514'; end if;
    if tg_op='DELETE' then raise exception 'Contribuicao nao pode ser apagada' using errcode='23514'; end if;
  elsif tg_table_name='personal_family_transfers' then
    if exists (select 1 from public.pending_family_contributions c where c.transfer_id=old.transfer_id and c.status='confirmed') then
      raise exception 'Contribuicao confirmada nao pode ser alterada' using errcode='23514';
    end if;
  elsif tg_table_name='family_financial_movements' then
    if exists (select 1 from public.personal_family_transfers t join public.pending_family_contributions c on c.transfer_id=t.transfer_id
               where t.family_movement_id=old.movement_id and c.status='confirmed') then
      raise exception 'Contribuicao confirmada nao pode ser alterada' using errcode='23514';
    end if;
  end if;
  if tg_op='DELETE' then return old; end if;
  return new;
end $$;
revoke all on function public.guard_confirmed_contribution() from public,anon,authenticated;
create trigger guard_contribution_decision before update or delete on public.pending_family_contributions
  for each row execute function public.guard_confirmed_contribution();
create trigger guard_confirmed_transfer before update or delete on public.personal_family_transfers
  for each row execute function public.guard_confirmed_contribution();
create trigger guard_confirmed_movement before update or delete on public.family_financial_movements
  for each row execute function public.guard_confirmed_contribution();
