-- Local Supabase only; fixtures rolled back after assertions.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_pending_family','QA','qa_pending_invite');
insert into public.profiles(user_id,email,name,family_id) values
 ('qa_pending_owner','qa_pending_owner@example.invalid','QA Owner','qa_pending_family'),
 ('qa_pending_member','qa_pending_member@example.invalid','QA Member','qa_pending_family');
insert into public.family_memberships(family_id,user_id,role) values
 ('qa_pending_family','qa_pending_owner','owner'), ('qa_pending_family','qa_pending_member','member');
set local role service_role;
do $$
declare v public.pending_family_contributions%rowtype; v2 public.pending_family_contributions%rowtype; n integer;
begin
  v := public.request_family_contribution('qa_pending_family','qa_pending_member',100,'2020-01-01','QA','qa_pending_key');
  if v.status <> 'pending' then raise exception 'not pending'; end if;
  select count(*) into n from public.personal_family_transfers where family_id='qa_pending_family';
  if n <> 0 then raise exception 'pending created a transfer'; end if;
  select count(*) into n from public.family_financial_movements where family_id='qa_pending_family';
  if n <> 0 then raise exception 'pending changed family cash'; end if;
  v2 := public.request_family_contribution('qa_pending_family','qa_pending_member',100,'2020-01-01','QA','qa_pending_key');
  if v2.contribution_id <> v.contribution_id then raise exception 'request was duplicated'; end if;
  begin
    perform public.request_family_contribution('qa_pending_family','qa_pending_member',101,'2020-01-01','QA','qa_pending_key');
    raise exception 'idempotency conflict not rejected';
  exception when unique_violation then null; end;
  begin
    perform public.decide_family_contribution('qa_pending_family','qa_pending_member',v.contribution_id,'confirmed',null);
    raise exception 'member confirmed contribution';
  exception when insufficient_privilege then null; end;
  v2 := public.decide_family_contribution('qa_pending_family','qa_pending_owner',v.contribution_id,'confirmed',null);
  if v2.status <> 'confirmed' or v2.transfer_id is null then raise exception 'confirmation failed'; end if;
  if not exists(select 1 from public.personal_family_transfers t join public.family_financial_movements m on m.movement_id=t.family_movement_id
    where t.transfer_id=v2.transfer_id and t.amount=100 and m.amount=100 and t.occurred_on=(clock_timestamp() at time zone 'America/Sao_Paulo')::date)
    then raise exception 'linked ledgers or effective month incorrect'; end if;
  perform public.decide_family_contribution('qa_pending_family','qa_pending_owner',v.contribution_id,'confirmed',null);
  select count(*) into n from public.personal_family_transfers where family_id='qa_pending_family';
  if n <> 1 then raise exception 'confirmation duplicated transfer'; end if;
  begin
    update public.personal_family_transfers set amount=101 where transfer_id=v2.transfer_id;
    raise exception 'confirmed transfer was mutable';
  exception when check_violation then
    if sqlerrm not like 'Contribuicao confirmada%' then raise; end if;
  end;
  begin
    delete from public.family_financial_movements where movement_id=(select family_movement_id from public.personal_family_transfers where transfer_id=v2.transfer_id);
    raise exception 'confirmed movement was deletable';
  exception when check_violation then
    if sqlerrm not like 'Contribuicao confirmada%' then raise; end if;
  end;
  begin
    perform public.decide_family_contribution('qa_pending_family','qa_pending_owner',v.contribution_id,'rejected','QA');
    raise exception 'confirmed contribution reversed';
  exception when check_violation then null; end;
  v := public.request_family_contribution('qa_pending_family','qa_pending_member',25,'2020-01-01','QA refusal','qa_reject');
  v2 := public.decide_family_contribution('qa_pending_family','qa_pending_owner',v.contribution_id,'rejected','Nao recebido');
  if v2.status <> 'rejected' or v2.transfer_id is not null then raise exception 'rejection failed'; end if;
  v := public.record_direct_family_contribution('qa_pending_family','qa_pending_owner','qa_pending_member',30,'Entrega QA','direct-test',null);
  if exists(select 1 from public.contribution_events where contribution_id=v.contribution_id and event_type='requested') then
    raise exception 'direct receipt generated a spurious request notice';
  end if;
  v2 := public.record_direct_family_contribution('qa_pending_family','qa_pending_owner','qa_pending_member',30,'Entrega QA','direct-test',null);
  if v.status <> 'confirmed' or v.contribution_id <> v2.contribution_id then raise exception 'direct receipt not idempotent'; end if;
  v := public.request_family_contribution('qa_pending_family','qa_pending_member',40,'2020-01-01','QA match','qa_match');
  v2 := public.record_direct_family_contribution('qa_pending_family','qa_pending_owner','qa_pending_member',40,'QA match','other-key',v.contribution_id);
  if v2.contribution_id <> v.contribution_id or v2.status <> 'confirmed' then raise exception 'pending match failed'; end if;
  if exists(select 1 from public.contribution_events where contribution_id=v.contribution_id and event_type='requested' and actor_id <> 'qa_pending_member') then
    raise exception 'matched member request lost its original actor';
  end if;
  select count(*) into n from public.contribution_audit where family_id='qa_pending_family' and actor_id='qa_pending_owner';
  if n <> 4 then raise exception 'decision audit missing or duplicated: %',n; end if;
  select count(*) into n from public.contribution_request_audit where family_id='qa_pending_family';
  if n <> 4 then raise exception 'request audit missing or duplicated: %',n; end if;
  select count(*) into n from public.contribution_events where family_id='qa_pending_family' and recipient_id='qa_pending_member' and event_type in ('confirmed','rejected');
  if n <> 4 then raise exception 'decision notification missing or duplicated: %',n; end if;
end $$;
set constraints all immediate;
rollback;
