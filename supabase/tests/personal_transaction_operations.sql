-- Run only against the local Supabase stacks. Synthetic records always roll back.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_tx_ops','QA','qa_tx_ops');
insert into public.profiles(user_id,email,name,family_id)
 values ('00000000-0000-4000-8008-000000000001','qa_tx_ops@example.invalid','QA','qa_tx_ops');
insert into public.family_memberships(family_id,user_id,role) values ('qa_tx_ops','00000000-0000-4000-8008-000000000001','owner');
insert into public.categories(category_id,family_id,kind,name,icon,default_value)
 values ('qa_tx_ops_cat','qa_tx_ops','fixed','QA','tag',0);
insert into public.personal_income_transactions(transaction_id,family_id,owner_user_id,category_id,occurred_on,amount,description,idempotency_key)
 values ('qa_tx_ops_income','qa_tx_ops','00000000-0000-4000-8008-000000000001',null,
   (now() at time zone 'America/Sao_Paulo')::date,100,'Before income','qa_tx_ops_income');
insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,total_amount,personal_amount,family_amount,category_id,idempotency_key)
 values ('qa_tx_ops_expense','qa_tx_ops','00000000-0000-4000-8008-000000000001','mixed','Before expense',
   (now() at time zone 'America/Sao_Paulo')::date,100,70,30,'qa_tx_ops_cat','qa_tx_ops_expense');
insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,total_amount,personal_amount,family_amount,category_id,idempotency_key)
 values ('qa_tx_ops_personal','qa_tx_ops','00000000-0000-4000-8008-000000000001','personal','Before personal expense',
   (now() at time zone 'America/Sao_Paulo')::date,25,25,0,'qa_tx_ops_cat','qa_tx_ops_personal');
insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,description,category_id,idempotency_key,source_personal_expense_id)
 values ('qa_tx_ops_move','qa_tx_ops','00000000-0000-4000-8008-000000000001','direct_family_expense',30,
   (now() at time zone 'America/Sao_Paulo')::date,'Before expense','qa_tx_ops_cat','qa_tx_ops_move','qa_tx_ops_expense');
insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,total_amount,personal_amount,family_amount,category_id,idempotency_key)
 values ('qa_tx_ops_reimbursed','qa_tx_ops','00000000-0000-4000-8008-000000000001','family','Reimbursed expense',
   (now() at time zone 'America/Sao_Paulo')::date,50,0,50,'qa_tx_ops_cat','qa_tx_ops_reimbursed');
insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,description,category_id,idempotency_key,source_personal_expense_id)
 values ('qa_tx_ops_reimbursed_move','qa_tx_ops','00000000-0000-4000-8008-000000000001','direct_family_expense',50,
   (now() at time zone 'America/Sao_Paulo')::date,'Reimbursed expense','qa_tx_ops_cat','qa_tx_ops_reimbursed_move','qa_tx_ops_reimbursed');
insert into public.family_reimbursements(reimbursement_id,family_id,expense_movement_id,requested_by_user_id,amount,description,status)
 values ('qa_tx_ops_reimbursement','qa_tx_ops','qa_tx_ops_reimbursed_move','00000000-0000-4000-8008-000000000001',50,'Already reimbursed','cancelled');
set local role service_role;
do $$ begin
 if has_table_privilege('authenticated','public.personal_transaction_audit','SELECT') then raise exception 'authenticated can read private audit'; end if;
 if has_table_privilege('authenticated','public.personal_transaction_audit','INSERT') then raise exception 'authenticated can write private audit'; end if;
 if has_table_privilege('service_role','public.personal_transaction_audit','UPDATE') then raise exception 'audit can be rewritten'; end if;
 if has_table_privilege('service_role','public.personal_transaction_audit','DELETE') then raise exception 'audit can be deleted'; end if;
end $$;
select public.operate_personal_financial_transaction('update','qa_tx_ops','00000000-0000-4000-8008-000000000001','00000000-0000-4000-8008-000000000001','qa_tx_ops_income','income','Updated income',(now() at time zone 'America/Sao_Paulo')::date,125,null,null,null,null);
select public.operate_personal_financial_transaction('update','qa_tx_ops','00000000-0000-4000-8008-000000000001','00000000-0000-4000-8008-000000000001','qa_tx_ops_personal','expense','Updated personal expense',(now() at time zone 'America/Sao_Paulo')::date,30,'personal',30,0,'qa_tx_ops_cat');
do $$ begin
 if (select amount from public.personal_income_transactions where transaction_id='qa_tx_ops_income')<>125 then raise exception 'income edit failed'; end if;
 if (select total_amount from public.personal_expense_transactions where transaction_id='qa_tx_ops_personal')<>30 then raise exception 'personal expense edit failed'; end if;
 if (select total_amount from public.personal_expense_transactions where transaction_id='qa_tx_ops_expense')<>100 then raise exception 'family-linked expense changed outside approval'; end if;
 if (select amount from public.family_financial_movements where movement_id='qa_tx_ops_move')<>30 then raise exception 'family movement changed outside approval'; end if;
 if (select count(*) from public.personal_transaction_audit where transaction_id in ('qa_tx_ops_income','qa_tx_ops_personal') and action='updated')<>2 then raise exception 'update audit missing'; end if;
 begin
   perform public.operate_personal_financial_transaction('update','qa_tx_ops','00000000-0000-4000-8008-000000000001','00000000-0000-4000-8008-000000000001','qa_tx_ops_expense','expense','Must require approval',(now() at time zone 'America/Sao_Paulo')::date,120,'mixed',80,40,'qa_tx_ops_cat');
   raise exception 'family-linked expense was edited directly';
 exception when insufficient_privilege then null;
 end;
 begin
   perform public.operate_personal_financial_transaction('update','qa_tx_ops','00000000-0000-4000-8008-000000000001','00000000-0000-4000-8008-000000000001','qa_tx_ops_reimbursed','expense','Must stay unchanged',(now() at time zone 'America/Sao_Paulo')::date,40,'family',0,40,'qa_tx_ops_cat');
   raise exception 'expense with reimbursement history was allowed to change';
 exception when others then
   if sqlerrm='expense with reimbursement history was allowed to change' then raise; end if;
   if sqlerrm<>'personal_expense_has_reimbursement_history' then raise; end if;
 end;
 if (select total_amount from public.personal_expense_transactions where transaction_id='qa_tx_ops_reimbursed')<>50 then raise exception 'reimbursed expense changed'; end if;
end $$;
reset role;
set local role authenticated;
do $$ begin
 begin
   perform public.operate_personal_financial_transaction('delete','qa_tx_ops','00000000-0000-4000-8008-000000000001','00000000-0000-4000-8008-000000000001','qa_tx_ops_reimbursed','expense');
   raise exception 'authenticated user called privileged transaction function';
 exception when insufficient_privilege then null;
 end;
end $$;
reset role;
set local role service_role;
select public.operate_personal_financial_transaction('delete','qa_tx_ops','00000000-0000-4000-8008-000000000001','00000000-0000-4000-8008-000000000001','qa_tx_ops_income','income');
do $$ begin
 if not exists(select 1 from public.personal_expense_transactions where transaction_id='qa_tx_ops_reimbursed') then raise exception 'protected row missing after income delete'; end if;
end $$;
do $$ begin
 begin
   perform public.operate_personal_financial_transaction('delete','qa_tx_ops','00000000-0000-4000-8008-000000000001','00000000-0000-4000-8008-000000000001','qa_tx_ops_expense','expense');
   raise exception 'family-linked expense was deleted directly';
 exception when insufficient_privilege then null;
 end;
end $$;
do $$ begin
 if not exists(select 1 from public.personal_expense_transactions where transaction_id='qa_tx_ops_reimbursed') then raise exception 'protected row missing after unrelated expense delete'; end if;
end $$;
do $$ begin
 if exists(select 1 from public.personal_income_transactions where transaction_id='qa_tx_ops_income') then raise exception 'income delete failed'; end if;
 if not exists(select 1 from public.personal_expense_transactions where transaction_id='qa_tx_ops_expense') then raise exception 'family-linked expense was deleted directly'; end if;
 if not exists(select 1 from public.family_financial_movements where movement_id='qa_tx_ops_move') then raise exception 'family movement was deleted directly'; end if;
 if not exists(select 1 from public.personal_expense_transactions where transaction_id='qa_tx_ops_reimbursed') then raise exception 'protected reimbursed expense was deleted'; end if;
 if (select count(*) from public.personal_transaction_audit where transaction_id='qa_tx_ops_income' and action='deleted')<>1 then raise exception 'income delete audit missing'; end if;
end $$;
rollback;
