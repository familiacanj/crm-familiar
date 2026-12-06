-- Record decisions atomically with their corresponding ledger changes.
create table public.contribution_audit (
  audit_id uuid primary key default gen_random_uuid(),
  contribution_id uuid not null references public.pending_family_contributions(contribution_id) on delete restrict,
  family_id text not null,
  actor_id text not null,
  contributor_id text not null,
  decision text not null check (decision in ('confirmed','rejected')),
  amount numeric(14,2) not null,
  transfer_id text,
  reason text,
  created_at timestamptz not null default clock_timestamp(),
  unique(contribution_id)
);
alter table public.contribution_audit enable row level security;
revoke all on public.contribution_audit from public,anon,authenticated,service_role;
grant select on public.contribution_audit to authenticated;
grant select,insert on public.contribution_audit to service_role;
create policy contribution_audit_manager on public.contribution_audit for select to authenticated using (
  exists (select 1 from public.family_memberships m where m.family_id=contribution_audit.family_id
    and m.user_id=(select auth.uid())::text and m.role in ('owner','admin'))
);
alter table public.contribution_events add column read_at timestamptz;

create or replace function public.audit_contribution_decision()
returns trigger language plpgsql security invoker set search_path=pg_catalog,public as $$
begin
  if old.status='pending' and new.status in ('confirmed','rejected') then
    insert into public.contribution_audit(contribution_id,family_id,actor_id,contributor_id,decision,amount,transfer_id,reason)
    values(new.contribution_id,new.family_id,new.decided_by,new.contributor_id,new.status,new.amount,new.transfer_id,new.decision_reason);
  end if;
  return new;
end $$;
revoke all on function public.audit_contribution_decision() from public,anon,authenticated;
create trigger audit_contribution_decision after update on public.pending_family_contributions
  for each row execute function public.audit_contribution_decision();
