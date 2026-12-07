alter table public.platform_announcements
  add column family_id text references public.families(family_id) on delete restrict,
  add column published_at timestamptz;
alter table public.platform_announcements drop constraint if exists platform_announcements_status_check;
alter table public.platform_announcements add constraint platform_announcements_status_check
  check (status in ('draft','published','archived'));
create index platform_announcements_published_scope_idx
  on public.platform_announcements(status,family_id,published_at desc);

create table public.notification_reads (
  reader_user_id text not null,
  notification_id text not null check (char_length(btrim(notification_id)) between 1 and 220),
  read_at timestamptz not null default now(),
  primary key (reader_user_id,notification_id)
);
alter table public.notification_reads enable row level security;
revoke all on public.notification_reads from public,anon,authenticated,service_role;
grant select,insert,update on public.notification_reads to service_role;

revoke all on public.platform_announcements from public,anon,authenticated,service_role;
grant select on public.platform_announcements to service_role;

alter table public.platform_admin_audit drop constraint if exists platform_admin_audit_action_check;
alter table public.platform_admin_audit add constraint platform_admin_audit_action_check check (action in (
  'platform.dashboard.viewed','platform.families.listed','platform.audit.viewed',
  'platform.announcement.published','family.announcement.published'
));

create or replace function public.publish_platform_announcement(p_actor_id uuid,p_title text,p_body text)
returns public.platform_announcements language plpgsql security definer set search_path=pg_catalog,public as $$
declare v public.platform_announcements%rowtype;
begin
  if p_actor_id is null or not exists(select 1 from public.platform_superadmins a where a.user_id=p_actor_id and a.role='superadmin') then
    raise exception 'platform_superadmin_required' using errcode='42501';
  end if;
  if char_length(btrim(coalesce(p_title,''))) not between 1 and 160 or char_length(btrim(coalesce(p_body,''))) not between 1 and 10000 then
    raise exception 'announcement_content_invalid' using errcode='22023';
  end if;
  insert into public.platform_announcements(created_by,title,body,status,published_at)
    values(p_actor_id,btrim(p_title),btrim(p_body),'published',now()) returning * into v;
  insert into public.platform_admin_audit(actor_user_id,action,details)
    values(p_actor_id,'platform.announcement.published',jsonb_build_object('announcement_id',v.announcement_id,'title_length',char_length(v.title)));
  return v;
end $$;
revoke all on function public.publish_platform_announcement(uuid,text,text) from public,anon,authenticated;
grant execute on function public.publish_platform_announcement(uuid,text,text) to service_role;

create or replace function public.publish_family_announcement(p_family_id text,p_actor_id uuid,p_title text,p_body text)
returns public.platform_announcements language plpgsql security definer set search_path=pg_catalog,public as $$
declare v public.platform_announcements%rowtype;
begin
  if p_family_id is null or p_actor_id is null or not exists(select 1 from public.family_memberships fm
    where fm.family_id=p_family_id and fm.user_id=p_actor_id::text and fm.role in ('owner','admin')) then
    raise exception 'family_manager_required' using errcode='42501';
  end if;
  if char_length(btrim(coalesce(p_title,''))) not between 1 and 160 or char_length(btrim(coalesce(p_body,''))) not between 1 and 10000 then
    raise exception 'announcement_content_invalid' using errcode='22023';
  end if;
  insert into public.platform_announcements(created_by,family_id,title,body,status,published_at)
    values(p_actor_id,p_family_id,btrim(p_title),btrim(p_body),'published',now()) returning * into v;
  insert into public.platform_admin_audit(actor_user_id,action,target_family_id,details)
    values(p_actor_id,'family.announcement.published',p_family_id,
      jsonb_build_object('announcement_id',v.announcement_id,'title_length',char_length(v.title)));
  return v;
end $$;
revoke all on function public.publish_family_announcement(text,uuid,text,text) from public,anon,authenticated;
grant execute on function public.publish_family_announcement(text,uuid,text,text) to service_role;

comment on table public.platform_announcements is
  'Published platform-wide (family_id null) or family-scoped administrative communications.';
comment on table public.notification_reads is
  'Append-only read receipts for scoped announcements; recipient authorization is enforced by the server API.';
