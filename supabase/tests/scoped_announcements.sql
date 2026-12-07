-- Local-only fixtures; the transaction rolls back every synthetic user and notice.
begin;
insert into auth.users(id,aud,role,email,raw_app_meta_data,raw_user_meta_data,created_at,updated_at)
 values ('00000000-0000-4000-8008-000000000081','authenticated','authenticated','qa_announce_owner@example.invalid','{}','{}',now(),now()),
        ('00000000-0000-4000-8008-000000000082','authenticated','authenticated','qa_announce_member@example.invalid','{}','{}',now(),now());
insert into public.families(family_id,name,invite_code) values ('qa_announce_family','QA announcements','qa_announce_family');
insert into public.profiles(user_id,email,name,family_id)
 values ('00000000-0000-4000-8008-000000000081','qa_announce_owner@example.invalid','Owner','qa_announce_family'),
        ('00000000-0000-4000-8008-000000000082','qa_announce_member@example.invalid','Member','qa_announce_family');
insert into public.family_memberships(family_id,user_id,role) values
 ('qa_announce_family','00000000-0000-4000-8008-000000000081','owner'),
 ('qa_announce_family','00000000-0000-4000-8008-000000000082','member');
insert into public.platform_superadmins(user_id) values('00000000-0000-4000-8008-000000000081');
set local role service_role;
do $$ declare global_id uuid; family_announcement_id uuid; begin
 if has_table_privilege('authenticated','public.platform_announcements','SELECT') then raise exception 'authenticated can read announcement table directly'; end if;
 if has_table_privilege('service_role','public.platform_announcements','INSERT') then raise exception 'service role can bypass announcement publish RPC'; end if;
 if has_table_privilege('authenticated','public.notification_reads','SELECT') then raise exception 'authenticated can read other users read receipts'; end if;
 global_id:=(public.publish_platform_announcement('00000000-0000-4000-8008-000000000081','Global notice','Maintenance')::public.platform_announcements).announcement_id;
 family_announcement_id:=(public.publish_family_announcement('qa_announce_family','00000000-0000-4000-8008-000000000081','Family notice','Meeting')::public.platform_announcements).announcement_id;
 if (select count(*) from public.platform_announcements where status='published')<>2 then raise exception 'published notices missing'; end if;
 if not exists(select 1 from public.platform_announcements where announcement_id=global_id and family_id is null) then raise exception 'platform notice is not global'; end if;
 if not exists(select 1 from public.platform_announcements where announcement_id=family_announcement_id and family_id='qa_announce_family') then raise exception 'family notice scope mismatch'; end if;
 if not exists(select 1 from public.platform_admin_audit where actor_user_id='00000000-0000-4000-8008-000000000081' and action='platform.announcement.published') then raise exception 'platform announcement audit missing'; end if;
 if not exists(select 1 from public.platform_admin_audit where actor_user_id='00000000-0000-4000-8008-000000000081' and action='family.announcement.published' and target_family_id='qa_announce_family') then raise exception 'family announcement audit missing'; end if;
 begin
   perform public.publish_family_announcement('qa_announce_family','00000000-0000-4000-8008-000000000082','Unauthorized','Must fail');
   raise exception 'family member published a manager announcement';
 exception when insufficient_privilege then null;
 end;
 begin
   perform public.publish_platform_announcement('00000000-0000-4000-8008-000000000082','Unauthorized','Must fail');
   raise exception 'non-superadmin published a platform announcement';
 exception when insufficient_privilege then null;
 end;
end $$;
reset role;
rollback;
