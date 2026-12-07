-- Fictitious local records only. Every request, decision and closure rolls back.
begin;
insert into public.families(family_id,name,invite_code) values('qa_correction_family','QA correction','qa_correction_family');
insert into public.profiles(user_id,email,name,family_id) values
  ('qa_correction_owner','qa_correction_owner@example.invalid','Manager','qa_correction_family'),
  ('qa_correction_member','qa_correction_member@example.invalid','Member','qa_correction_family');
insert into public.family_memberships(family_id,user_id,role) values
  ('qa_correction_family','qa_correction_owner','owner'),('qa_correction_family','qa_correction_member','member');
insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,
  total_amount,personal_amount,family_amount,idempotency_key) values
  ('qa_correction_edit','qa_correction_family','qa_correction_member','mixed','Private purchase detail',current_date,100,40,60,'qa_edit'),
  ('qa_correction_reject','qa_correction_family','qa_correction_member','family','Whole family purchase',current_date,50,0,50,'qa_reject'),
  ('qa_correction_expire','qa_correction_family','qa_correction_member','family','Pending family purchase',current_date,20,0,20,'qa_expire');
insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,description,
  idempotency_key,source_personal_expense_id) values
  ('qa_correction_move1','qa_correction_family','qa_correction_member','direct_family_expense',60,current_date,'Private purchase detail','qa_mv1','qa_correction_edit'),
  ('qa_correction_move2','qa_correction_family','qa_correction_member','direct_family_expense',50,current_date,'Whole family purchase','qa_mv2','qa_correction_reject'),
  ('qa_correction_move3','qa_correction_family','qa_correction_member','direct_family_expense',20,current_date,'Pending family purchase','qa_mv3','qa_correction_expire');
set local role service_role;
do $$
declare edit_request uuid; reject_request uuid; expire_request uuid; result jsonb;
begin
  if has_table_privilege('authenticated','public.family_financial_change_requests','SELECT') then raise exception 'authenticated can directly read correction requests'; end if;
  if has_table_privilege('authenticated','public.family_financial_change_audit','SELECT') or has_table_privilege('authenticated','public.family_financial_change_events','SELECT') then raise exception 'authenticated can directly read correction audit or events'; end if;
  result:=public.request_family_expense_change('qa_correction_family','qa_correction_member','qa_correction_edit',20,'A parcela familiar foi calculada incorretamente.');
  edit_request:=(result->>'request_id')::uuid;
  result:=public.request_family_expense_change('qa_correction_family','qa_correction_member','qa_correction_edit',20,'A mesma solicitação foi repetida.');
  if result->>'request_id'<>edit_request::text or result->>'already_pending'<>'true' then raise exception 'duplicate request was not idempotent'; end if;
  begin
    perform public.operate_personal_financial_transaction('update','qa_correction_family','qa_correction_member','qa_correction_member',
      'qa_correction_edit','expense','New private description',current_date,100,'mixed',40,60,null);
    raise exception 'member bypassed approval to change family expense';
  exception when insufficient_privilege then null; end;
  begin
    update public.family_financial_movements set amount=0,voided_at=now(),voided_by_user_id='qa_correction_owner',void_reason='Direct test'
      where movement_id='qa_correction_move1';
    raise exception 'service role bypassed approval to change family movement';
  exception when insufficient_privilege then null; end;
  result:=public.decide_family_expense_change('qa_correction_family','qa_correction_owner',edit_request,'approved',null);
  if result->>'status'<>'approved' then raise exception 'correction was not approved'; end if;
  if not exists(select 1 from public.personal_expense_transactions where transaction_id='qa_correction_edit'
    and total_amount=100 and personal_amount=80 and family_amount=20 and scope='mixed') then raise exception 'approved allocation is inconsistent'; end if;
  if not exists(select 1 from public.family_financial_movements where movement_id='qa_correction_move1' and amount=20 and voided_at is null) then raise exception 'family movement was not updated'; end if;
  if not exists(select 1 from public.family_financial_change_audit where request_id=edit_request and action='approved') then raise exception 'approval audit is missing'; end if;
  if not exists(select 1 from public.personal_transaction_audit where transaction_id='qa_correction_edit'
    and actor_user_id='qa_correction_owner' and before_data->>'description'='Private purchase detail'
    and (after_data->>'family_amount')::numeric=20) then raise exception 'owner-only personal audit is missing'; end if;
  if not exists(select 1 from public.family_financial_change_events where request_id=edit_request and recipient_user_id='qa_correction_member' and event_type='approved') then raise exception 'approval event is missing'; end if;

  reject_request:=(public.request_family_expense_change('qa_correction_family','qa_correction_member','qa_correction_reject',30,'The family amount needs review.')->>'request_id')::uuid;
  result:=public.decide_family_expense_change('qa_correction_family','qa_correction_owner',reject_request,'rejected','Receipt does not support the requested amount.');
  if result->>'status'<>'rejected' or not exists(select 1 from public.personal_expense_transactions where transaction_id='qa_correction_reject' and family_amount=50) then raise exception 'rejection modified the original expense'; end if;

  expire_request:=(public.request_family_expense_change('qa_correction_family','qa_correction_member','qa_correction_expire',0,'Remove the family share from the wrong category.')->>'request_id')::uuid;
  result:=public.close_family_financial_period('qa_correction_family',extract(year from current_date)::int,extract(month from current_date)::int,'qa_correction_owner');
  if not exists(select 1 from public.family_financial_change_requests where request_id=expire_request and status='expired') then raise exception 'month close did not expire its pending request'; end if;
  if not exists(select 1 from public.family_financial_change_events where request_id=expire_request and recipient_user_id='qa_correction_member' and event_type='expired') then raise exception 'expired request notification is missing'; end if;
end $$;
reset role;
rollback;
