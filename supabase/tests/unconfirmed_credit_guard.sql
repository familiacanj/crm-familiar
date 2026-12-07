-- Execute only on the local isolated database; synthetic rows are rolled back.
begin;
insert into public.families(family_id,name,invite_code) values('qa_credit_guard','QA','qa_credit_guard');
insert into public.profiles(user_id,email,name,family_id) values('qa_credit_user','qa_credit@example.invalid','QA','qa_credit_guard');
insert into public.family_memberships(family_id,user_id,role) values('qa_credit_guard','qa_credit_user','member');
set local role service_role;
do $$
begin
  begin
    insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,description,idempotency_key)
    values('qa_unconfirmed_credit','qa_credit_guard','qa_credit_user','personal_to_family_transfer',10,current_date,'QA','qa_unconfirmed_credit');
    set constraints confirmed_family_credit_guard immediate;
    raise exception 'unconfirmed credit accepted';
  exception when check_violation then
    if sqlerrm not like 'Credito exige contribuicao confirmada%' then raise; end if;
  end;
  begin
    insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,description,idempotency_key)
    values('qa_legacy_credit','qa_credit_guard','qa_credit_user','cash_contribution',10,current_date,'QA','qa_legacy_credit');
    set constraints confirmed_family_credit_guard immediate;
    raise exception 'legacy direct credit accepted';
  exception when check_violation then
    if sqlerrm not like 'Credito direto legado%' then raise; end if;
  end;
end $$;
rollback;
