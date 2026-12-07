-- Synthetic fixture in local Supabase only; rollback removes it.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_write_family','QA','qa_write_family');
insert into public.profiles(user_id,email,name,family_id) values ('qa_write_user','qa_write@example.invalid','QA','qa_write_family');
insert into public.family_memberships(family_id,user_id,role) values ('qa_write_family','qa_write_user','member');
set local role service_role;
do $$
declare v public.pending_family_contributions%rowtype;
begin
  v := public.request_family_contribution('qa_write_family','qa_write_user',10,current_date,'QA','qa_write');
  begin
    update public.pending_family_contributions set amount=999 where contribution_id=v.contribution_id;
    raise exception 'direct update unexpectedly allowed';
  exception when insufficient_privilege then null; end;
  begin
    delete from public.pending_family_contributions where contribution_id=v.contribution_id;
    raise exception 'direct delete unexpectedly allowed';
  exception when insufficient_privilege then null; end;
  begin
    insert into public.pending_family_contributions(family_id,contributor_id,amount,requested_on,description,idempotency_key)
      values('qa_write_family','qa_write_user',99,current_date,'QA','qa_direct');
    raise exception 'direct insert unexpectedly allowed';
  exception when insufficient_privilege then null; end;
  begin
    truncate public.pending_family_contributions;
    raise exception 'direct truncate unexpectedly allowed';
  exception when insufficient_privilege then null; end;
end $$;
rollback;
