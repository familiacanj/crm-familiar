-- Synthetic identities; run only on the local Supabase and roll back.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_notice_a','QA A','qa_notice_a'),('qa_notice_b','QA B','qa_notice_b');
insert into public.profiles(user_id,email,name,family_id) values
 ('00000000-0000-4000-8002-000000000001','qa_notice_owner@example.invalid','Owner','qa_notice_a'),
 ('00000000-0000-4000-8002-000000000002','qa_notice_member@example.invalid','Member','qa_notice_a'),
 ('00000000-0000-4000-8002-000000000003','qa_notice_other@example.invalid','Other','qa_notice_b');
insert into public.family_memberships(family_id,user_id,role) values
 ('qa_notice_a','00000000-0000-4000-8002-000000000001','owner'),
 ('qa_notice_a','00000000-0000-4000-8002-000000000002','member'),
 ('qa_notice_b','00000000-0000-4000-8002-000000000003','owner');
set local role service_role;
do $$
declare v public.pending_family_contributions%rowtype;
begin
  v := public.request_family_contribution('qa_notice_a','00000000-0000-4000-8002-000000000002',10,current_date,'QA','qa_notice');
  perform public.decide_family_contribution('qa_notice_a','00000000-0000-4000-8002-000000000001',v.contribution_id,'confirmed',null);
end $$;
set local role authenticated;
do $$
declare n integer;
begin
  perform set_config('request.jwt.claim.sub','00000000-0000-4000-8002-000000000001',true);
  select count(*) into n from public.contribution_events where family_id='qa_notice_a';
  if n <> 1 then raise exception 'owner notification scope incorrect: %',n; end if;
  select count(*) into n from public.contribution_audit where family_id='qa_notice_a';
  if n <> 1 then raise exception 'owner audit missing: %',n; end if;
  perform set_config('request.jwt.claim.sub','00000000-0000-4000-8002-000000000002',true);
  select count(*) into n from public.contribution_events where family_id='qa_notice_a';
  if n <> 1 then raise exception 'member notification scope incorrect: %',n; end if;
  select count(*) into n from public.contribution_audit where family_id='qa_notice_a';
  if n <> 0 then raise exception 'member can view manager audit'; end if;
  perform set_config('request.jwt.claim.sub','00000000-0000-4000-8002-000000000003',true);
  select count(*) into n from public.contribution_events where family_id='qa_notice_a';
  if n <> 0 then raise exception 'cross-family notification leak'; end if;
  select count(*) into n from public.contribution_audit where family_id='qa_notice_a';
  if n <> 0 then raise exception 'cross-family audit leak'; end if;
end $$;
set constraints all immediate;
rollback;
