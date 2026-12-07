-- Preserve the value that historical budget queries would have shown before
-- a recurring default changes. Explicit monthly entries retain precedence.
-- This does not reconstruct changes made before this migration.
create table public.recurring_default_history (
  family_id text not null references public.families(family_id) on delete restrict,
  ref_type text not null check (ref_type in ('member','category','personal')),
  ref_id text not null,
  owner_user_id text,
  year integer not null check (year between 2000 and 2200),
  month integer not null check (month between 1 and 12),
  value numeric not null,
  captured_at timestamptz not null default clock_timestamp(),
  primary key (family_id,ref_type,ref_id,year,month),
  check ((ref_type='personal' and owner_user_id is not null) or (ref_type <> 'personal' and owner_user_id is null))
);
alter table public.recurring_default_history enable row level security;
revoke all on public.recurring_default_history from public,anon,authenticated,service_role;
grant select on public.recurring_default_history to authenticated,service_role;
create policy recurring_default_history_read on public.recurring_default_history for select to authenticated using (
  (ref_type='personal' and owner_user_id=(select auth.uid())::text)
  or (ref_type <> 'personal' and family_id=public.current_family_id())
);

create or replace function public.capture_recurring_default_history()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
declare v_type text; v_id text; v_owner text; v_old numeric; v_new numeric; cutoff date;
begin
  if tg_table_name='members' then
    v_type := 'member'; v_id := old.member_id; v_old := old.default_income; v_new := new.default_income;
  elsif tg_table_name='categories' then
    v_type := 'category'; v_id := old.category_id; v_old := old.default_value; v_new := new.default_value;
  elsif tg_table_name='personal_financial_items' then
    v_type := 'personal'; v_id := old.item_id; v_owner := old.owner_user_id; v_old := old.default_value; v_new := new.default_value;
  else
    raise exception 'Unexpected recurring history source';
  end if;
  if v_old is not distinct from v_new then return new; end if;
  cutoff := date_trunc('month',clock_timestamp() at time zone 'America/Sao_Paulo')::date;
  insert into public.recurring_default_history(family_id,ref_type,ref_id,owner_user_id,year,month,value)
  select old.family_id,v_type,v_id,v_owner,extract(year from period)::integer,extract(month from period)::integer,v_old
  from generate_series(date '2000-01-01',cutoff - interval '1 month',interval '1 month') period
  on conflict (family_id,ref_type,ref_id,year,month) do nothing;
  return new;
end $$;
revoke all on function public.capture_recurring_default_history() from public,anon,authenticated;
create trigger capture_member_default_history before update of default_income on public.members
 for each row execute function public.capture_recurring_default_history();
create trigger capture_category_default_history before update of default_value on public.categories
 for each row execute function public.capture_recurring_default_history();
create trigger capture_personal_default_history before update of default_value on public.personal_financial_items
 for each row execute function public.capture_recurring_default_history();
