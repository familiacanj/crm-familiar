-- Require every new family cash credit to be backed by a confirmed pending
-- contribution and the matching personal-side transfer at transaction end.
-- Existing historical rows remain untouched and readable.
create or replace function public.guard_confirmed_family_credit()
returns trigger language plpgsql security invoker set search_path=pg_catalog,public as $$
begin
  if new.kind = 'cash_contribution' then
    raise exception 'Credito direto legado nao e permitido' using errcode='23514';
  end if;
  if new.kind = 'personal_to_family_transfer' and not exists (
    select 1 from public.personal_family_transfers t
    join public.pending_family_contributions c on c.transfer_id=t.transfer_id
    where t.family_movement_id=new.movement_id and t.family_id=new.family_id
      and t.owner_user_id=new.created_by_user_id and t.direction='personal_to_family'
      and t.amount=new.amount and c.family_id=new.family_id and c.contributor_id=t.owner_user_id
      and c.amount=new.amount and c.status='confirmed'
  ) then
    raise exception 'Credito exige contribuicao confirmada vinculada' using errcode='23514';
  end if;
  return new;
end $$;
revoke all on function public.guard_confirmed_family_credit() from public,anon,authenticated;
create constraint trigger confirmed_family_credit_guard
  after insert or update on public.family_financial_movements
  deferrable initially deferred for each row execute function public.guard_confirmed_family_credit();
