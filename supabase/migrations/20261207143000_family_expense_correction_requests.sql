-- Member-requested corrections to the family allocation of a directly paid
-- personal expense. The original expense remains recorded and auditable.
alter table public.family_financial_movements
  add column voided_at timestamptz,
  add column voided_by_user_id text,
  add column void_reason text,
  add constraint family_financial_movements_voided_by_fkey
    foreign key (family_id,voided_by_user_id)
    references public.family_memberships(family_id,user_id) on delete restrict,
  add constraint family_financial_movements_void_fields_check
    check ((voided_at is null and voided_by_user_id is null and void_reason is null)
      or (voided_at is not null and voided_by_user_id is not null
        and char_length(btrim(coalesce(void_reason,''))) between 1 and 500));
alter table public.family_financial_movements drop constraint if exists family_financial_movements_amount_check;
alter table public.family_financial_movements add constraint family_financial_movements_amount_check
  check (amount > 0 or (amount = 0 and voided_at is not null));

create table public.family_financial_change_requests (
  request_id uuid primary key default gen_random_uuid(),
  family_id text not null references public.families(family_id) on delete restrict,
  owner_user_id text not null,
  transaction_id text not null references public.personal_expense_transactions(transaction_id) on delete restrict,
  source_family_amount numeric(14,2) not null check (source_family_amount > 0),
  requested_family_amount numeric(14,2) not null check (requested_family_amount >= 0),
  source_fingerprint text not null check (char_length(source_fingerprint)=32),
  reason text not null check (char_length(btrim(reason)) between 1 and 500),
  status text not null default 'pending' check (status in ('pending','approved','rejected','expired')),
  requested_at timestamptz not null default now(),
  decided_by_user_id text,
  decided_at timestamptz,
  decision_reason text,
  foreign key (family_id,owner_user_id) references public.family_memberships(family_id,user_id) on delete restrict,
  foreign key (family_id,decided_by_user_id) references public.family_memberships(family_id,user_id) on delete restrict,
  check ((status='pending' and decided_by_user_id is null and decided_at is null)
      or (status<>'pending' and decided_by_user_id is not null and decided_at is not null))
);
create unique index family_financial_change_one_pending_per_expense
  on public.family_financial_change_requests(transaction_id) where status='pending';
create index family_financial_change_family_status_idx
  on public.family_financial_change_requests(family_id,status,requested_at desc);
create index family_financial_change_owner_idx
  on public.family_financial_change_requests(family_id,owner_user_id,requested_at desc);

create table public.family_financial_change_audit (
  audit_id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.family_financial_change_requests(request_id) on delete restrict,
  family_id text not null references public.families(family_id) on delete restrict,
  actor_user_id text not null,
  action text not null check (action in ('requested','approved','rejected','expired')),
  before_data jsonb not null,
  after_data jsonb not null,
  created_at timestamptz not null default now(),
  foreign key (family_id,actor_user_id) references public.family_memberships(family_id,user_id) on delete restrict
);
create index family_financial_change_audit_family_idx
  on public.family_financial_change_audit(family_id,created_at desc);

create table public.family_financial_change_events (
  event_id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.family_financial_change_requests(request_id) on delete restrict,
  family_id text not null references public.families(family_id) on delete restrict,
  recipient_user_id text not null,
  event_type text not null check (event_type in ('requested','approved','rejected','expired')),
  created_at timestamptz not null default now(),
  unique (request_id,event_type,recipient_user_id),
  foreign key (family_id,recipient_user_id) references public.family_memberships(family_id,user_id) on delete restrict
);
create index family_financial_change_events_recipient_idx
  on public.family_financial_change_events(family_id,recipient_user_id,created_at desc);

alter table public.family_financial_change_requests enable row level security;
alter table public.family_financial_change_audit enable row level security;
alter table public.family_financial_change_events enable row level security;
revoke all on public.family_financial_change_requests,public.family_financial_change_audit,public.family_financial_change_events
  from public,anon,authenticated,service_role;
grant select on public.family_financial_change_requests,public.family_financial_change_audit,public.family_financial_change_events to service_role;

create or replace function public.guard_approved_family_expense_change()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
declare v_request_id text:=current_setting('crm.family_financial_change_request',true);
begin
  if old.family_amount>0 or (tg_op='UPDATE' and new.family_amount>0) then
    if v_request_id is null or not exists(select 1 from public.family_financial_change_requests r
      where r.request_id=v_request_id::uuid and r.transaction_id=old.transaction_id
        and r.family_id=old.family_id and r.status='pending'
        and r.requested_family_amount=new.family_amount) then
      raise exception 'family_expense_change_requires_approval' using errcode='42501';
    end if;
  end if;
  if tg_op='DELETE' then return old; end if;
  return new;
end $$;
revoke all on function public.guard_approved_family_expense_change() from public,anon,authenticated,service_role;
drop trigger if exists guard_approved_family_expense_change on public.personal_expense_transactions;
create trigger guard_approved_family_expense_change before update or delete on public.personal_expense_transactions
  for each row execute function public.guard_approved_family_expense_change();

create or replace function public.request_family_expense_change(
  p_family_id text,p_owner_user_id text,p_transaction_id text,p_new_family_amount numeric,p_reason text
) returns jsonb language plpgsql security definer set search_path=pg_catalog,public as $$
declare
  v_exp public.personal_expense_transactions%rowtype;
  v_movement public.family_financial_movements%rowtype;
  v_existing public.family_financial_change_requests%rowtype;
  v_request public.family_financial_change_requests%rowtype;
  v_fingerprint text;
  v_manager text;
  v_current date:=date_trunc('month',clock_timestamp() at time zone 'America/Sao_Paulo')::date;
  v_manager_id text;
begin
  if p_family_id is null or p_owner_user_id is null or char_length(btrim(coalesce(p_reason,''))) not between 1 and 500
    or p_new_family_amount is null or p_new_family_amount<0 then
    raise exception 'financial_change_request_invalid' using errcode='22023';
  end if;
  select role into v_manager from public.family_memberships where family_id=p_family_id and user_id=p_owner_user_id for share;
  if coalesce(v_manager,'') not in ('member','owner','admin') then raise exception 'family_member_request_required' using errcode='42501'; end if;
  select * into v_exp from public.personal_expense_transactions where transaction_id=p_transaction_id
    and family_id=p_family_id and owner_user_id=p_owner_user_id for update;
  if not found or v_exp.family_amount<=0 then raise exception 'family_expense_not_found' using errcode='P0002'; end if;
  if p_new_family_amount>=v_exp.total_amount or round(p_new_family_amount,2)=v_exp.family_amount then
    raise exception 'family_correction_amount_unchanged_or_invalid' using errcode='22023';
  end if;
  if date_trunc('month',v_exp.occurred_on)::date<>v_current or exists(select 1 from public.family_financial_period_closures c
    where c.family_id=p_family_id and c.year=extract(year from v_exp.occurred_on)::integer
      and c.month=extract(month from v_exp.occurred_on)::integer) then
    raise exception 'financial_period_closed' using errcode='23514';
  end if;
  select * into v_movement from public.family_financial_movements where source_personal_expense_id=p_transaction_id for update;
  if v_movement.movement_id is null or v_movement.kind<>'direct_family_expense' or v_movement.voided_at is not null
    or exists(select 1 from public.family_reimbursements r where r.expense_movement_id=v_movement.movement_id) then
    raise exception 'family_expense_not_correctable' using errcode='23514';
  end if;
  v_fingerprint:=md5(jsonb_build_object('transaction_id',v_exp.transaction_id,'scope',v_exp.scope,
    'occurred_on',v_exp.occurred_on,'total_amount',v_exp.total_amount,'personal_amount',v_exp.personal_amount,
    'family_amount',v_exp.family_amount,'category_id',v_exp.category_id,'description',v_exp.description,
    'movement_id',v_movement.movement_id,'movement_amount',v_movement.amount)::text);
  select * into v_existing from public.family_financial_change_requests where transaction_id=p_transaction_id and status='pending' for update;
  if found then return jsonb_build_object('request_id',v_existing.request_id,'status','pending','already_pending',true); end if;
  insert into public.family_financial_change_requests(family_id,owner_user_id,transaction_id,source_family_amount,
    requested_family_amount,source_fingerprint,reason)
  values(p_family_id,p_owner_user_id,p_transaction_id,v_exp.family_amount,round(p_new_family_amount,2),v_fingerprint,btrim(p_reason))
  returning * into v_request;
  insert into public.family_financial_change_audit(request_id,family_id,actor_user_id,action,before_data,after_data)
    values(v_request.request_id,p_family_id,p_owner_user_id,'requested',jsonb_build_object('family_amount',v_exp.family_amount),
      jsonb_build_object('family_amount',round(p_new_family_amount,2),'reason',btrim(p_reason)));
  for v_manager_id in select user_id from public.family_memberships where family_id=p_family_id and role in ('owner','admin') loop
    insert into public.family_financial_change_events(request_id,family_id,recipient_user_id,event_type)
      values(v_request.request_id,p_family_id,v_manager_id,'requested') on conflict do nothing;
  end loop;
  return jsonb_build_object('request_id',v_request.request_id,'status','pending','already_pending',false);
end $$;
revoke all on function public.request_family_expense_change(text,text,text,numeric,text) from public,anon,authenticated;
grant execute on function public.request_family_expense_change(text,text,text,numeric,text) to service_role;

create or replace function public.decide_family_expense_change(
  p_family_id text,p_manager_id text,p_request_id uuid,p_decision text,p_reason text default null
) returns jsonb language plpgsql security definer set search_path=pg_catalog,public as $$
declare
  v_request public.family_financial_change_requests%rowtype;
  v_exp public.personal_expense_transactions%rowtype;
  v_movement public.family_financial_movements%rowtype;
  v_role text;
  v_fingerprint text;
  v_after_personal numeric;
  v_after_scope text;
  v_period date;
  v_current date:=date_trunc('month',clock_timestamp() at time zone 'America/Sao_Paulo')::date;
begin
  if p_decision not in ('approved','rejected') or p_family_id is null or p_manager_id is null or p_request_id is null
    or (p_decision='rejected' and char_length(btrim(coalesce(p_reason,''))) not between 1 and 500) then
    raise exception 'financial_change_decision_invalid' using errcode='22023';
  end if;
  select role into v_role from public.family_memberships where family_id=p_family_id and user_id=p_manager_id for share;
  if coalesce(v_role,'') not in ('owner','admin') then raise exception 'family_manager_required' using errcode='42501'; end if;
  select * into v_request from public.family_financial_change_requests where request_id=p_request_id and family_id=p_family_id for update;
  if not found then raise exception 'financial_change_request_not_found' using errcode='P0002'; end if;
  if v_request.status<>'pending' then raise exception 'financial_change_request_already_decided' using errcode='23505'; end if;
  if p_manager_id=v_request.owner_user_id and v_role not in ('owner','admin') then raise exception 'request_owner_cannot_approve' using errcode='42501'; end if;
  select * into v_exp from public.personal_expense_transactions where transaction_id=v_request.transaction_id
    and family_id=p_family_id and owner_user_id=v_request.owner_user_id for update;
  select * into v_movement from public.family_financial_movements where source_personal_expense_id=v_request.transaction_id for update;
  v_period:=date_trunc('month',v_exp.occurred_on)::date;
  v_fingerprint:=md5(jsonb_build_object('transaction_id',v_exp.transaction_id,'scope',v_exp.scope,
    'occurred_on',v_exp.occurred_on,'total_amount',v_exp.total_amount,'personal_amount',v_exp.personal_amount,
    'family_amount',v_exp.family_amount,'category_id',v_exp.category_id,'description',v_exp.description,
    'movement_id',v_movement.movement_id,'movement_amount',v_movement.amount)::text);
  if v_period<>v_current or exists(select 1 from public.family_financial_period_closures c where c.family_id=p_family_id
      and c.year=extract(year from v_period)::integer and c.month=extract(month from v_period)::integer)
      or v_fingerprint is distinct from v_request.source_fingerprint then
    update public.family_financial_change_requests set status='expired',decided_by_user_id=p_manager_id,
      decided_at=now(),decision_reason='O lançamento mudou ou o período foi encerrado.' where request_id=p_request_id;
    insert into public.family_financial_change_audit(request_id,family_id,actor_user_id,action,before_data,after_data)
      values(p_request_id,p_family_id,p_manager_id,'expired',jsonb_build_object('status','pending'),jsonb_build_object('status','expired'));
    insert into public.family_financial_change_events(request_id,family_id,recipient_user_id,event_type)
      values(p_request_id,p_family_id,v_request.owner_user_id,'expired') on conflict do nothing;
    return jsonb_build_object('request_id',p_request_id,'status','expired');
  end if;
  if p_decision='rejected' then
    update public.family_financial_change_requests set status='rejected',decided_by_user_id=p_manager_id,
      decided_at=now(),decision_reason=btrim(p_reason) where request_id=p_request_id;
    insert into public.family_financial_change_audit(request_id,family_id,actor_user_id,action,before_data,after_data)
      values(p_request_id,p_family_id,p_manager_id,'rejected',jsonb_build_object('family_amount',v_exp.family_amount),
        jsonb_build_object('family_amount',v_exp.family_amount,'reason',btrim(p_reason)));
    insert into public.family_financial_change_events(request_id,family_id,recipient_user_id,event_type)
      values(p_request_id,p_family_id,v_request.owner_user_id,'rejected') on conflict do nothing;
    return jsonb_build_object('request_id',p_request_id,'status','rejected');
  end if;
  if v_movement.movement_id is null or v_movement.kind<>'direct_family_expense' or v_movement.voided_at is not null
    or exists(select 1 from public.family_reimbursements r where r.expense_movement_id=v_movement.movement_id) then
    raise exception 'family_expense_not_correctable' using errcode='23514';
  end if;
  v_after_personal:=v_exp.total_amount-v_request.requested_family_amount;
  v_after_scope:=case when v_request.requested_family_amount=0 then 'personal'
    when v_after_personal=0 then 'family' else 'mixed' end;
  perform set_config('crm.family_financial_change_request',p_request_id::text,true);
  update public.personal_expense_transactions set family_amount=v_request.requested_family_amount,
    personal_amount=v_after_personal,scope=v_after_scope where transaction_id=v_exp.transaction_id;
  if v_request.requested_family_amount=0 then
    update public.family_financial_movements set amount=0,voided_at=now(),voided_by_user_id=p_manager_id,
      void_reason=btrim(v_request.reason) where movement_id=v_movement.movement_id;
  else
    update public.family_financial_movements set amount=v_request.requested_family_amount where movement_id=v_movement.movement_id;
  end if;
  update public.family_financial_change_requests set status='approved',decided_by_user_id=p_manager_id,
    decided_at=now(),decision_reason=nullif(btrim(coalesce(p_reason,'')),'') where request_id=p_request_id;
  insert into public.family_financial_change_audit(request_id,family_id,actor_user_id,action,before_data,after_data)
    values(p_request_id,p_family_id,p_manager_id,'approved',jsonb_build_object('family_amount',v_exp.family_amount),
      jsonb_build_object('family_amount',v_request.requested_family_amount));
  insert into public.family_financial_change_events(request_id,family_id,recipient_user_id,event_type)
    values(p_request_id,p_family_id,v_request.owner_user_id,'approved') on conflict do nothing;
  return jsonb_build_object('request_id',p_request_id,'status','approved');
end $$;
revoke all on function public.decide_family_expense_change(text,text,uuid,text,text) from public,anon,authenticated;
grant execute on function public.decide_family_expense_change(text,text,uuid,text,text) to service_role;

create or replace function public.expire_family_expense_changes_on_close()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
declare v_request record;
begin
  for v_request in
    update public.family_financial_change_requests r set status='expired',decided_by_user_id=new.closed_by_user_id,
      decided_at=now(),decision_reason='O mês foi encerrado antes da decisão.'
    from public.personal_expense_transactions e
    where r.transaction_id=e.transaction_id and r.family_id=new.family_id and r.status='pending'
      and extract(year from e.occurred_on)::integer=new.year and extract(month from e.occurred_on)::integer=new.month
    returning r.request_id,r.family_id,r.owner_user_id,r.source_family_amount,r.requested_family_amount
  loop
    insert into public.family_financial_change_audit(request_id,family_id,actor_user_id,action,before_data,after_data)
      values(v_request.request_id,v_request.family_id,new.closed_by_user_id,'expired',
        jsonb_build_object('status','pending','family_amount',v_request.source_family_amount),
        jsonb_build_object('status','expired','requested_family_amount',v_request.requested_family_amount));
    insert into public.family_financial_change_events(request_id,family_id,recipient_user_id,event_type)
      values(v_request.request_id,v_request.family_id,v_request.owner_user_id,'expired') on conflict do nothing;
  end loop;
  return new;
end $$;
revoke all on function public.expire_family_expense_changes_on_close() from public,anon,authenticated,service_role;
create trigger expire_family_expense_changes_on_close after insert on public.family_financial_period_closures
  for each row execute function public.expire_family_expense_changes_on_close();

comment on table public.family_financial_change_requests is
  'Owner-private expense correction requests. Managers see only the family allocation, date, category and requester reason.';
comment on table public.family_financial_change_audit is
  'Append-only audit of family allocation correction decisions; intentionally excludes personal descriptions and totals.';
