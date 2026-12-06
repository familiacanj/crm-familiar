-- Pending contributions do not write either effective ledger until confirmed.
create table public.pending_family_contributions (
  contribution_id uuid primary key default gen_random_uuid(),
  family_id text not null references public.families(family_id) on delete restrict,
  contributor_id text not null,
  amount numeric(14,2) not null check (amount > 0),
  requested_on date not null,
  description text not null check (char_length(btrim(description)) between 1 and 240),
  idempotency_key text not null check (char_length(btrim(idempotency_key)) between 1 and 160),
  status text not null default 'pending' check (status in ('pending','confirmed','rejected')),
  decided_by text,
  decided_at timestamptz,
  decision_reason text,
  transfer_id text references public.personal_family_transfers(transfer_id) on delete restrict,
  created_at timestamptz not null default now(),
  unique (family_id, contributor_id, idempotency_key),
  check ((status = 'pending' and decided_by is null and decided_at is null and transfer_id is null)
      or (status = 'confirmed' and decided_by is not null and decided_at is not null and transfer_id is not null)
      or (status = 'rejected' and decided_by is not null and decided_at is not null and transfer_id is null and decision_reason is not null and length(btrim(decision_reason)) > 0))
);
create table public.contribution_events (
  event_id uuid primary key default gen_random_uuid(),
  contribution_id uuid not null references public.pending_family_contributions(contribution_id) on delete restrict,
  family_id text not null,
  actor_id text not null,
  recipient_id text not null,
  event_type text not null check (event_type in ('requested','confirmed','rejected')),
  created_at timestamptz not null default now(),
  unique(contribution_id,recipient_id,event_type)
);
alter table public.pending_family_contributions enable row level security;
alter table public.contribution_events enable row level security;
revoke all on public.pending_family_contributions, public.contribution_events from public, anon, authenticated;
grant select on public.pending_family_contributions, public.contribution_events to authenticated;
grant all on public.pending_family_contributions, public.contribution_events to service_role;
create policy contribution_owner_or_manager on public.pending_family_contributions for select to authenticated
using (contributor_id = (select auth.uid())::text or exists (
  select 1 from public.family_memberships m where m.family_id = pending_family_contributions.family_id
  and m.user_id = (select auth.uid())::text and m.role in ('owner','admin')));
create policy contribution_event_recipient on public.contribution_events for select to authenticated
using (recipient_id = (select auth.uid())::text);

create or replace function public.request_family_contribution(p_family_id text,p_user_id text,p_amount numeric,p_date date,p_description text,p_key text)
returns public.pending_family_contributions language plpgsql security invoker set search_path=pg_catalog,public as $$
declare v public.pending_family_contributions%rowtype;
begin
  if not exists (select 1 from public.family_memberships where family_id=p_family_id and user_id=p_user_id) then
    raise exception 'Usuario nao pertence a familia' using errcode='42501';
  end if;
  if p_amount is null or p_amount <= 0 or p_date is null or length(btrim(coalesce(p_description,'')))=0 or length(btrim(coalesce(p_key,'')))=0 then
    raise exception 'Dados invalidos' using errcode='22023';
  end if;
  insert into public.pending_family_contributions(family_id,contributor_id,amount,requested_on,description,idempotency_key)
  values(p_family_id,p_user_id,round(p_amount,2),p_date,btrim(p_description),btrim(p_key))
  on conflict (family_id,contributor_id,idempotency_key) do nothing returning * into v;
  if v.contribution_id is null then
    select * into v from public.pending_family_contributions where family_id=p_family_id and contributor_id=p_user_id and idempotency_key=btrim(p_key);
    if v.amount <> round(p_amount,2) or v.requested_on <> p_date or v.description <> btrim(p_description) then
      raise exception 'Chave ja utilizada com dados diferentes' using errcode='23505';
    end if;
  else
    insert into public.contribution_events(contribution_id,family_id,actor_id,recipient_id,event_type)
    select v.contribution_id,p_family_id,p_user_id,m.user_id,'requested' from public.family_memberships m
      where m.family_id=p_family_id and m.role in ('owner','admin') on conflict do nothing;
  end if;
  return v;
end $$;

create or replace function public.decide_family_contribution(p_family_id text,p_manager_id text,p_contribution_id uuid,p_decision text,p_reason text default null)
returns public.pending_family_contributions language plpgsql security invoker set search_path=pg_catalog,public as $$
declare v public.pending_family_contributions%rowtype; v_transfer text; v_today date := (clock_timestamp() at time zone 'America/Sao_Paulo')::date;
begin
  if not exists(select 1 from public.family_memberships where family_id=p_family_id and user_id=p_manager_id and role in ('owner','admin')) then
    raise exception 'Apenas administradores podem decidir' using errcode='42501';
  end if;
  select * into v from public.pending_family_contributions where family_id=p_family_id and contribution_id=p_contribution_id for update;
  if not found then raise exception 'Contribuicao nao encontrada' using errcode='P0002'; end if;
  if p_decision is null or p_decision not in ('confirmed','rejected') then raise exception 'Decisao invalida' using errcode='22023'; end if;
  if v.status <> 'pending' then
    if v.status=p_decision then return v; end if;
    raise exception 'Contribuicao ja decidida' using errcode='23514';
  end if;
  if p_decision='rejected' and length(btrim(coalesce(p_reason,'')))=0 then raise exception 'Informe o motivo' using errcode='22023'; end if;
  if p_decision='confirmed' then
    select transfer_id into v_transfer from public.record_personal_family_transfer(p_family_id,v.contributor_id,'personal_to_family',v.amount,v_today,v.description,'confirmed:'||v.contribution_id::text);
    if v_transfer is null then raise exception 'Transferencia nao criada'; end if;
  end if;
  update public.pending_family_contributions set status=p_decision, decided_by=p_manager_id, decided_at=clock_timestamp(),
    decision_reason=case when p_decision='rejected' then btrim(p_reason) else null end, transfer_id=v_transfer
    where contribution_id=v.contribution_id returning * into v;
  insert into public.contribution_events(contribution_id,family_id,actor_id,recipient_id,event_type)
    values(v.contribution_id,p_family_id,p_manager_id,v.contributor_id,p_decision) on conflict do nothing;
  return v;
end $$;
revoke all on function public.request_family_contribution(text,text,numeric,date,text,text) from public,anon,authenticated;
revoke all on function public.decide_family_contribution(text,text,uuid,text,text) from public,anon,authenticated;
grant execute on function public.request_family_contribution(text,text,numeric,date,text,text) to service_role;
grant execute on function public.decide_family_contribution(text,text,uuid,text,text) to service_role;
