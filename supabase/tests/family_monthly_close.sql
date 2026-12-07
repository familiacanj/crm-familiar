-- Execute only on a local Supabase stack. Synthetic family records roll back.
begin;
insert into public.families(family_id,name,invite_code) values('qa_period_close','QA close','qa_period_close');
insert into public.profiles(user_id,email,name,family_id)
 values('00000000-0000-4000-8008-000000000051','qa_close_owner@example.invalid','QA owner','qa_period_close'),
       ('00000000-0000-4000-8008-000000000052','qa_close_member@example.invalid','QA member','qa_period_close');
insert into public.family_memberships(family_id,user_id,role) values
 ('qa_period_close','00000000-0000-4000-8008-000000000051','owner'),
 ('qa_period_close','00000000-0000-4000-8008-000000000052','member');
insert into public.categories(category_id,family_id,kind,name,icon,default_value)
 values('qa_period_close_cat','qa_period_close','fixed','QA close','tag',0);
insert into public.entries(family_id,year,month,ref_type,ref_id,value)
 values('qa_period_close',extract(year from now() at time zone 'America/Sao_Paulo')::int,
   extract(month from now() at time zone 'America/Sao_Paulo')::int,'category','qa_period_close_cat',125);
insert into public.personal_expense_transactions(transaction_id,family_id,owner_user_id,scope,description,occurred_on,total_amount,personal_amount,family_amount,category_id,idempotency_key)
 values('qa_period_close_shared','qa_period_close','00000000-0000-4000-8008-000000000052','mixed','Shared expense',
   (now() at time zone 'America/Sao_Paulo')::date,100,70,30,'qa_period_close_cat','qa_period_close_shared'),
       ('qa_period_close_private','qa_period_close','00000000-0000-4000-8008-000000000052','personal','Private expense',
   (now() at time zone 'America/Sao_Paulo')::date,50,50,0,'qa_period_close_cat','qa_period_close_private');
insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,description,category_id,idempotency_key,source_personal_expense_id)
 values('qa_period_close_move','qa_period_close','00000000-0000-4000-8008-000000000052','direct_family_expense',30,
   (now() at time zone 'America/Sao_Paulo')::date,'Shared expense','qa_period_close_cat','qa_period_close_move','qa_period_close_shared');

set local role service_role;
do $$ declare y int:=extract(year from now() at time zone 'America/Sao_Paulo')::int; m int:=extract(month from now() at time zone 'America/Sao_Paulo')::int; result jsonb; begin
 if has_table_privilege('authenticated','public.family_financial_period_closures','SELECT') then raise exception 'members can read close ledger directly'; end if;
 if has_table_privilege('authenticated','public.family_financial_period_closures','INSERT') then raise exception 'members can write close ledger directly'; end if;
 begin
   perform public.close_family_financial_period('qa_period_close',y,m,'00000000-0000-4000-8008-000000000052');
   raise exception 'member closed family period';
 exception when insufficient_privilege then null;
 end;
 perform public.close_family_financial_period('qa_period_close',y,m,'00000000-0000-4000-8008-000000000051');
 result:=public.close_family_financial_period('qa_period_close',y,m,'00000000-0000-4000-8008-000000000051');
 if (result->>'already_closed')::boolean is not true then raise exception 'repeated close was not idempotent'; end if;
 if (select count(*) from public.family_financial_period_closures where family_id='qa_period_close')<>1 then raise exception 'closure ledger missing'; end if;
 if ((select snapshot->>'entry_count' from public.family_financial_period_closures where family_id='qa_period_close'))::int<>1 then raise exception 'entry snapshot count mismatch'; end if;
 if ((select snapshot->>'entry_value_total' from public.family_financial_period_closures where family_id='qa_period_close'))::numeric<>125 then raise exception 'entry snapshot total mismatch'; end if;
 if ((select snapshot->>'member_paid_family_expense_total' from public.family_financial_period_closures where family_id='qa_period_close'))::numeric<>30 then raise exception 'shared expense snapshot leaked or miscounted'; end if;
 if (select snapshot->'family_movement_totals'->>'direct_family_expense' from public.family_financial_period_closures where family_id='qa_period_close')::numeric<>30 then raise exception 'movement snapshot mismatch'; end if;
 if (select count(*) from public.personal_transaction_audit where family_id='qa_period_close')<>0 then raise exception 'private transaction audit was exposed into family close'; end if;
 begin
   insert into public.entries(family_id,year,month,ref_type,ref_id,value) values('qa_period_close',y,m,'category','qa_period_close_cat',1);
   raise exception 'entry write after close was allowed';
 exception when check_violation or insufficient_privilege then null;
 end;
 begin
   update public.family_financial_movements set amount=31 where movement_id='qa_period_close_move';
   raise exception 'family movement update after close was allowed';
 exception when check_violation or insufficient_privilege then null;
 end;
 begin
   update public.personal_expense_transactions set family_amount=31,personal_amount=69,total_amount=100 where transaction_id='qa_period_close_shared';
   raise exception 'family-linked personal expense update after close was allowed';
 exception when check_violation or insufficient_privilege then null;
 end;
 update public.personal_expense_transactions set description='Private edit remains private' where transaction_id='qa_period_close_private';
 if (select count(*) from public.family_financial_period_closures where family_id='qa_period_close')<>1 then raise exception 'private edit changed closure'; end if;
end $$;
reset role;
rollback;
