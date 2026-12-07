-- goal_deposits is period-scoped through goals and does not carry family_id.
-- Read the optional field from the trigger row as JSON so all guarded tables
-- can safely share the same period trigger.
create or replace function public.guard_budget_period()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
declare
  v_family text := coalesce(to_jsonb(new)->>'family_id',to_jsonb(old)->>'family_id');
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
