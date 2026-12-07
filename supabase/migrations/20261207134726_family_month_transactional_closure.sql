-- Explicit family-period close. The advisory lock serializes close with all
-- family-affecting writes for the same family and month.
create table public.family_financial_period_closures (
  closure_id uuid primary key default gen_random_uuid(),
  family_id text not null references public.families(family_id) on delete restrict,
  year integer not null check (year between 2000 and 2200),
  month integer not null check (month between 1 and 12),
  closed_by_user_id text not null,
  closed_at timestamptz not null default now(),
  snapshot jsonb not null,
  unique (family_id, year, month),
  foreign key (family_id, closed_by_user_id)
    references public.family_memberships(family_id, user_id) on delete restrict
);
create index family_financial_period_closures_family_period_idx
  on public.family_financial_period_closures(family_id, year desc, month desc);
alter table public.family_financial_period_closures enable row level security;
revoke all on public.family_financial_period_closures from public, anon, authenticated, service_role;
grant select on public.family_financial_period_closures to service_role;

create or replace function public.guard_budget_period()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
declare
  v_family text := coalesce(new.family_id,old.family_id);
  v_current date := date_trunc('month',clock_timestamp() at time zone 'America/Sao_Paulo')::date;
  v_period date;
begin
  for v_period in
    select distinct candidate from unnest(array[
      case when tg_op<>'INSERT' then make_date(old.year,old.month,1) end,
      case when tg_op<>'DELETE' then make_date(new.year,new.month,1) end
    ]) as periods(candidate) where candidate is not null order by candidate
  loop
    if v_period<v_current then
      raise exception 'O mês está encerrado e não pode ser alterado.' using errcode='23514';
    end if;
    if tg_table_name in ('entries','bill_payments') then
      perform pg_advisory_xact_lock(hashtext(v_family),extract(year from v_period)::integer*100+extract(month from v_period)::integer);
      if exists(select 1 from public.family_financial_period_closures c where c.family_id=v_family
        and c.year=extract(year from v_period)::integer and c.month=extract(month from v_period)::integer) then
        raise exception 'O fechamento deste mês impede alterações no orçamento familiar.' using errcode='23514';
      end if;
    end if;
  end loop;
  if tg_op='DELETE' then return old; end if;
  return new;
end $$;
revoke all on function public.guard_budget_period() from public,anon,authenticated,service_role;

create or replace function public.guard_dated_financial_period()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
declare
  v_family text := coalesce(new.family_id,old.family_id);
  v_current date := date_trunc('month',clock_timestamp() at time zone 'America/Sao_Paulo')::date;
  v_period date;
  v_family_effect boolean := false;
begin
  if tg_table_name in ('family_financial_movements','personal_family_transfers') then
    v_family_effect:=true;
  elsif tg_table_name='personal_expense_transactions' then
    v_family_effect:=coalesce(old.family_amount,0)>0 or coalesce(new.family_amount,0)>0;
  end if;
  for v_period in
    select distinct candidate from unnest(array[
      case when tg_op<>'INSERT' then date_trunc('month',old.occurred_on)::date end,
      case when tg_op<>'DELETE' then date_trunc('month',new.occurred_on)::date end
    ]) as periods(candidate) where candidate is not null order by candidate
  loop
    if v_period<v_current then
      raise exception 'O mês está encerrado e não pode ser alterado.' using errcode='23514';
    end if;
    if v_family_effect then
      perform pg_advisory_xact_lock(hashtext(v_family),extract(year from v_period)::integer*100+extract(month from v_period)::integer);
      if exists(select 1 from public.family_financial_period_closures c where c.family_id=v_family
        and c.year=extract(year from v_period)::integer and c.month=extract(month from v_period)::integer) then
        raise exception 'O fechamento deste mês impede alterações em lançamentos da família.' using errcode='23514';
      end if;
    end if;
  end loop;
  if tg_op='DELETE' then return old; end if;
  return new;
end $$;
revoke all on function public.guard_dated_financial_period() from public,anon,authenticated,service_role;

create or replace function public.close_family_financial_period(p_family_id text,p_year integer,p_month integer,p_actor_id text)
returns jsonb language plpgsql security definer set search_path=pg_catalog,public as $$
declare
  v_role text;
  v_current date := date_trunc('month',clock_timestamp() at time zone 'America/Sao_Paulo')::date;
  v_period date;
  v_existing public.family_financial_period_closures%rowtype;
  v_snapshot jsonb;
  v_closure public.family_financial_period_closures%rowtype;
begin
  if p_family_id is null or p_actor_id is null or p_year is null or p_month is null
     or p_year not between 2000 and 2200 or p_month not between 1 and 12 then
    raise exception 'period_invalid' using errcode='22023';
  end if;
  v_period:=make_date(p_year,p_month,1);
  if v_period>v_current then raise exception 'future_period_cannot_close' using errcode='22023'; end if;
  select fm.role into v_role from public.family_memberships fm
    where fm.family_id=p_family_id and fm.user_id=p_actor_id for share;
  if coalesce(v_role,'') not in ('owner','admin') then raise exception 'family_manager_required' using errcode='42501'; end if;

  perform pg_advisory_xact_lock(hashtext(p_family_id),p_year*100+p_month);
  select * into v_existing from public.family_financial_period_closures c
    where c.family_id=p_family_id and c.year=p_year and c.month=p_month;
  if found then
    return jsonb_build_object('closed',true,'already_closed',true,'closure_id',v_existing.closure_id,
      'closed_at',v_existing.closed_at,'snapshot',v_existing.snapshot);
  end if;

  v_snapshot:=jsonb_build_object(
    'entry_count',(select count(*) from public.entries e where e.family_id=p_family_id and e.year=p_year and e.month=p_month),
    'entry_value_total',(select coalesce(sum(e.value),0) from public.entries e where e.family_id=p_family_id and e.year=p_year and e.month=p_month),
    'paid_bill_count',(select count(*) from public.bill_payments b where b.family_id=p_family_id and b.year=p_year and b.month=p_month),
    'family_movement_totals',(select coalesce(jsonb_object_agg(m.kind,m.total), '{}'::jsonb) from (
      select ffm.kind,sum(ffm.amount) total from public.family_financial_movements ffm
      where ffm.family_id=p_family_id and ffm.occurred_on>=v_period and ffm.occurred_on<(v_period+interval '1 month')::date
      group by ffm.kind) m),
    'member_paid_family_expense_total',(select coalesce(sum(e.family_amount),0) from public.personal_expense_transactions e
      where e.family_id=p_family_id and e.family_amount>0 and e.occurred_on>=v_period and e.occurred_on<(v_period+interval '1 month')::date),
    'pending_contribution_count',(select count(*) from public.pending_family_contributions pfc
      where pfc.family_id=p_family_id and pfc.status='pending' and pfc.requested_on>=v_period and pfc.requested_on<(v_period+interval '1 month')::date)
  );
  insert into public.family_financial_period_closures(family_id,year,month,closed_by_user_id,snapshot)
    values(p_family_id,p_year,p_month,p_actor_id,v_snapshot) returning * into v_closure;
  return jsonb_build_object('closed',true,'already_closed',false,'closure_id',v_closure.closure_id,
    'closed_at',v_closure.closed_at,'snapshot',v_snapshot);
end $$;
revoke all on function public.close_family_financial_period(text,integer,integer,text) from public,anon,authenticated;
grant execute on function public.close_family_financial_period(text,integer,integer,text) to service_role;

create or replace function public.get_family_financial_period_closure(p_family_id text,p_year integer,p_month integer)
returns jsonb language sql stable security definer set search_path=pg_catalog,public as $$
  select coalesce((select jsonb_build_object('closed',true,'closure_id',c.closure_id,'closed_at',c.closed_at,'snapshot',c.snapshot)
    from public.family_financial_period_closures c where c.family_id=p_family_id and c.year=p_year and c.month=p_month),
    jsonb_build_object('closed',false))
$$;
revoke all on function public.get_family_financial_period_closure(text,integer,integer) from public,anon,authenticated;
grant execute on function public.get_family_financial_period_closure(text,integer,integer) to service_role;

comment on table public.family_financial_period_closures is
  'Immutable month-end snapshot; serialization lock prevents races with family-affecting financial writes.';
