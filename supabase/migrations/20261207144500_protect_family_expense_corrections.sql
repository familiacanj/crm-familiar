alter table public.family_financial_change_requests
  add column source_snapshot jsonb not null default '{}'::jsonb;

create or replace function public.capture_family_change_request_snapshot()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
begin
  select to_jsonb(e) into new.source_snapshot from public.personal_expense_transactions e
    where e.transaction_id=new.transaction_id and e.family_id=new.family_id and e.owner_user_id=new.owner_user_id;
  if new.source_snapshot is null then raise exception 'family_expense_not_found' using errcode='P0002'; end if;
  return new;
end $$;
revoke all on function public.capture_family_change_request_snapshot() from public,anon,authenticated,service_role;
create trigger capture_family_change_request_snapshot before insert on public.family_financial_change_requests
  for each row execute function public.capture_family_change_request_snapshot();

create or replace function public.audit_family_change_request_to_owner()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
declare v_after jsonb;
begin
  if old.status='pending' and new.status='approved' then
    select to_jsonb(e) into v_after from public.personal_expense_transactions e
      where e.transaction_id=new.transaction_id and e.family_id=new.family_id and e.owner_user_id=new.owner_user_id;
    if v_after is null then raise exception 'approved_expense_missing' using errcode='P0002'; end if;
    insert into public.personal_transaction_audit(family_id,owner_user_id,actor_user_id,transaction_id,transaction_kind,
      action,before_data,after_data)
    values(new.family_id,new.owner_user_id,new.decided_by_user_id,new.transaction_id,'expense','updated',new.source_snapshot,v_after);
  end if;
  return new;
end $$;
revoke all on function public.audit_family_change_request_to_owner() from public,anon,authenticated,service_role;
create trigger audit_family_change_request_to_owner after update of status on public.family_financial_change_requests
  for each row execute function public.audit_family_change_request_to_owner();

create or replace function public.guard_family_financial_movement_correction()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
declare v_request_id text:=current_setting('crm.family_financial_change_request',true);
begin
  if old.kind='direct_family_expense' and old.source_personal_expense_id is not null
    and (new.amount is distinct from old.amount or new.voided_at is distinct from old.voided_at
      or new.voided_by_user_id is distinct from old.voided_by_user_id or new.void_reason is distinct from old.void_reason) then
    if v_request_id is null or not exists(select 1 from public.family_financial_change_requests r
      where r.request_id=v_request_id::uuid and r.transaction_id=old.source_personal_expense_id
        and r.family_id=old.family_id and r.status='pending'
        and r.requested_family_amount=new.amount
        and ((new.amount=0 and new.voided_at is not null and new.voided_by_user_id is not null and new.void_reason is not null)
          or (new.amount>0 and new.voided_at is null and new.voided_by_user_id is null and new.void_reason is null))) then
      raise exception 'family_movement_change_requires_approval' using errcode='42501';
    end if;
  end if;
  return new;
end $$;
revoke all on function public.guard_family_financial_movement_correction() from public,anon,authenticated,service_role;
create trigger guard_family_financial_movement_correction before update on public.family_financial_movements
  for each row execute function public.guard_family_financial_movement_correction();
