-- Local-only synthetic rows; rollback removes all fixtures and settings.
begin;
set local session_replication_role = replica;
insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,total_amount,personal_amount,family_amount,idempotency_key)
values ('qa_closed_expense','qa_family','qa_user','personal','QA','2020-01-01',10,10,0,'qa_expense');
insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,occurred_on,amount,description,idempotency_key)
values ('qa_closed_income','qa_family','qa_user','2020-01-01',10,'QA','qa_income');
insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,occurred_on,amount,description,idempotency_key)
values ('qa_current_income','qa_family','qa_user',(now() at time zone 'America/Sao_Paulo')::date,10,'QA','qa_current');
insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,description,idempotency_key)
values ('qa_closed_movement','qa_family','qa_user','cash_contribution',10,'2020-01-01','QA','qa_movement');
insert into public.personal_family_transfers(transfer_id,family_id,owner_user_id,direction,amount,occurred_on,description,family_movement_id,idempotency_key)
values ('qa_closed_transfer','qa_family','qa_user','personal_to_family',10,'2020-01-01','QA','qa_closed_movement','qa_transfer');
insert into public.personal_financial_entries(item_id,family_id,owner_user_id,year,month,value)
values ('qa_closed_item','qa_family','qa_user',2020,1,10);
insert into public.goal_deposits(goal_id,year,month,amount) values ('qa_closed_goal',2020,1,10);
set local session_replication_role = origin;
set local role service_role;
do $$
declare tbl text;
begin
  foreach tbl in array array['personal_expense_transactions','personal_income_transactions','family_financial_movements','personal_family_transfers'] loop
    begin
      execute format('update public.%I set occurred_on=current_date where occurred_on = date ''2020-01-01'' and family_id = ''qa_family''',tbl);
      raise exception 'closed update allowed in %',tbl;
    exception when check_violation then
      if sqlerrm not like 'O mês está encerrado%' then raise; end if;
    end;
    begin
      execute format('delete from public.%I where occurred_on = date ''2020-01-01'' and family_id = ''qa_family''',tbl);
      raise exception 'closed deletion allowed in %',tbl;
    exception when check_violation then
      if sqlerrm not like 'O mês está encerrado%' then raise; end if;
    end;
  end loop;
  foreach tbl in array array['personal_financial_entries','goal_deposits'] loop
    begin
      execute format('update public.%I set year=2099 where year=2020',tbl);
      raise exception 'closed update allowed in %',tbl;
    exception when check_violation then
      if sqlerrm not like 'O mês está encerrado%' then raise; end if;
    end;
    begin
      execute format('delete from public.%I where year=2020',tbl);
      raise exception 'closed deletion allowed in %',tbl;
    exception when check_violation then
      if sqlerrm not like 'O mês está encerrado%' then raise; end if;
    end;
  end loop;
  begin
    insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,occurred_on,amount,description,idempotency_key)
    values ('qa_new_old_income','qa_family','qa_user','2020-01-01',10,'QA','qa_new_old');
    raise exception 'closed insert allowed';
  exception when check_violation then
    if sqlerrm not like 'O mês está encerrado%' then raise; end if;
  end;
  begin
    update public.personal_income_transactions set occurred_on='2020-01-01' where transaction_id='qa_current_income';
    raise exception 'moving an open transaction into a closed period was allowed';
  exception when check_violation then
    if sqlerrm not like 'O mês está encerrado%' then raise; end if;
  end;
end $$;
rollback;
