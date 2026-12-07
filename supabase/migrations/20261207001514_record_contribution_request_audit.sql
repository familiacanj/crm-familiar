-- Append-only request history; independent from recipient notifications.
create table public.contribution_request_audit (
  contribution_id uuid primary key references public.pending_family_contributions(contribution_id) on delete restrict,
  family_id text not null,
  contributor_id text not null,
  requested_on date not null,
  amount numeric(14,2) not null,
  created_at timestamptz not null default clock_timestamp()
);
alter table public.contribution_request_audit enable row level security;
revoke all on public.contribution_request_audit from public,anon,authenticated,service_role;
grant select on public.contribution_request_audit to authenticated,service_role;
create policy contribution_request_audit_manager on public.contribution_request_audit for select to authenticated using (
  exists(select 1 from public.family_memberships m where m.family_id=contribution_request_audit.family_id
    and m.user_id=(select auth.uid())::text and m.role in ('owner','admin'))
);
create or replace function public.audit_contribution_request()
returns trigger language plpgsql security definer set search_path=pg_catalog,public as $$
begin
  insert into public.contribution_request_audit(contribution_id,family_id,contributor_id,requested_on,amount)
  values(new.contribution_id,new.family_id,new.contributor_id,new.requested_on,new.amount);
  return new;
end $$;
revoke all on function public.audit_contribution_request() from public,anon,authenticated;
create trigger audit_contribution_request after insert on public.pending_family_contributions
  for each row execute function public.audit_contribution_request();
