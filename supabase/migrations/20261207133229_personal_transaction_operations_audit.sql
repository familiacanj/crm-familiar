create table public.personal_transaction_audit (
  audit_id uuid primary key default gen_random_uuid(),
  family_id text not null,
  owner_user_id text not null,
  actor_user_id text not null,
  transaction_id text not null,
  transaction_kind text not null check (transaction_kind in ('income','expense')),
  action text not null check (action in ('updated','deleted')),
  before_data jsonb not null,
  after_data jsonb,
  created_at timestamptz not null default now(),
  check ((action='updated' and after_data is not null) or (action='deleted' and after_data is null))
);
create index personal_transaction_audit_owner_idx
  on public.personal_transaction_audit(family_id,owner_user_id,created_at desc);
alter table public.personal_transaction_audit enable row level security;
revoke all on public.personal_transaction_audit from public,anon,authenticated,service_role;
grant select,insert on public.personal_transaction_audit to service_role;

create or replace function public.operate_personal_financial_transaction(
  p_action text,
  p_family_id text,
  p_owner_user_id text,
  p_actor_user_id text,
  p_transaction_id text,
  p_kind text,
  p_description text default null,
  p_occurred_on date default null,
  p_amount numeric default null,
  p_scope text default null,
  p_personal_amount numeric default null,
  p_family_amount numeric default null,
  p_category_id text default null
)
returns jsonb language plpgsql security definer set search_path=pg_catalog,public as $$
declare
  v_income public.personal_income_transactions%rowtype;
  v_expense public.personal_expense_transactions%rowtype;
  v_movement public.family_financial_movements%rowtype;
  v_before jsonb;
  v_after jsonb;
begin
  if p_action is null or p_action not in ('update','delete') or p_kind is null or p_kind not in ('income','expense') then
    raise exception 'personal_transaction_operation_invalid';
  end if;
  if p_family_id is null or p_owner_user_id is null or p_actor_user_id is distinct from p_owner_user_id
     or not exists (select 1 from public.family_memberships fm
       where fm.family_id=p_family_id and fm.user_id=p_owner_user_id) then
    raise exception 'personal_transaction_owner_required';
  end if;

  if p_kind='income' then
    select * into v_income from public.personal_income_transactions
      where transaction_id=p_transaction_id and family_id=p_family_id and owner_user_id=p_owner_user_id
      for update;
    if not found then raise exception 'personal_income_not_found'; end if;
    v_before := to_jsonb(v_income);
    if p_action='update' then
      if char_length(btrim(coalesce(p_description,''))) not between 1 and 240 or p_occurred_on is null
         or p_amount is null or p_amount<=0 or p_amount>1000000000 then raise exception 'personal_income_update_invalid'; end if;
      if p_category_id is not null and not exists(select 1 from public.categories c where c.family_id=p_family_id
          and c.category_id=p_category_id and c.kind='income_extra') then raise exception 'personal_income_category_invalid'; end if;
      update public.personal_income_transactions set description=btrim(p_description),occurred_on=p_occurred_on,
        amount=round(p_amount,2),category_id=p_category_id where transaction_id=p_transaction_id returning * into v_income;
      v_after := to_jsonb(v_income);
    else
      delete from public.personal_income_transactions where transaction_id=p_transaction_id;
    end if;
  else
    select * into v_expense from public.personal_expense_transactions
      where transaction_id=p_transaction_id and family_id=p_family_id and owner_user_id=p_owner_user_id
      for update;
    if not found then raise exception 'personal_expense_not_found'; end if;
    v_before := to_jsonb(v_expense);
    select * into v_movement from public.family_financial_movements
      where source_personal_expense_id=p_transaction_id for update;
    if v_movement.movement_id is not null and exists(select 1 from public.family_reimbursements r
        where r.expense_movement_id=v_movement.movement_id) then
      raise exception 'personal_expense_has_reimbursement_history';
    end if;
    if p_action='update' then
      if char_length(btrim(coalesce(p_description,''))) not between 1 and 240 or p_occurred_on is null
         or p_amount is null or p_amount<=0 or p_amount>1000000000 or p_scope is null or p_scope not in ('personal','family','mixed')
         or p_personal_amount is null or p_personal_amount<0 or p_personal_amount>1000000000
         or p_family_amount is null or p_family_amount<0 or p_family_amount>1000000000
         or round(p_amount,2)<>round(p_personal_amount+p_family_amount,2) then
        raise exception 'personal_expense_update_invalid'; end if;
      if (p_scope='personal' and (p_personal_amount<>p_amount or p_family_amount<>0))
        or (p_scope='family' and (p_family_amount<>p_amount or p_personal_amount<>0))
        or (p_scope='mixed' and (p_personal_amount<=0 or p_family_amount<=0)) then
        raise exception 'personal_expense_split_invalid'; end if;
      if p_category_id is not null and not exists(select 1 from public.categories c where c.family_id=p_family_id
          and c.category_id=p_category_id and c.kind in ('fixed','variable')) then raise exception 'personal_expense_category_invalid'; end if;
      update public.personal_expense_transactions set scope=p_scope,description=btrim(p_description),occurred_on=p_occurred_on,
        total_amount=round(p_amount,2),personal_amount=round(p_personal_amount,2),family_amount=round(p_family_amount,2),
        category_id=p_category_id where transaction_id=p_transaction_id returning * into v_expense;
      if v_expense.family_amount=0 and v_movement.movement_id is not null then
        delete from public.family_financial_movements where movement_id=v_movement.movement_id;
      elsif v_expense.family_amount>0 and v_movement.movement_id is not null then
        update public.family_financial_movements set amount=v_expense.family_amount,occurred_on=v_expense.occurred_on,
          description=v_expense.description,category_id=v_expense.category_id where movement_id=v_movement.movement_id;
      elsif v_expense.family_amount>0 then
        insert into public.family_financial_movements(movement_id,family_id,created_by_user_id,kind,amount,occurred_on,
          description,category_id,idempotency_key,source_personal_expense_id)
        values ('fmove_'||replace(gen_random_uuid()::text,'-',''),p_family_id,p_owner_user_id,'direct_family_expense',
          v_expense.family_amount,v_expense.occurred_on,v_expense.description,v_expense.category_id,
          'personal-expense-edit:'||p_transaction_id,p_transaction_id);
      end if;
      v_after := to_jsonb(v_expense);
    else
      if v_movement.movement_id is not null then
        delete from public.family_financial_movements where movement_id=v_movement.movement_id;
      end if;
      delete from public.personal_expense_transactions where transaction_id=p_transaction_id;
    end if;
  end if;

  insert into public.personal_transaction_audit(family_id,owner_user_id,actor_user_id,transaction_id,transaction_kind,
    action,before_data,after_data)
  values (p_family_id,p_owner_user_id,p_actor_user_id,p_transaction_id,p_kind,
    case when p_action='update' then 'updated' else 'deleted' end,v_before,v_after);
  return jsonb_build_object('transaction_id',p_transaction_id,'kind',p_kind,
    'action',case when p_action='update' then 'updated' else 'deleted' end);
end $$;
revoke all on function public.operate_personal_financial_transaction(text,text,text,text,text,text,text,date,numeric,text,numeric,numeric,text)
  from public,anon,authenticated;
grant execute on function public.operate_personal_financial_transaction(text,text,text,text,text,text,text,date,numeric,text,numeric,numeric,text)
  to service_role;

comment on table public.personal_transaction_audit is
  'Immutable before/after snapshots for owner-initiated edits/deletes of personal income and expenses; family effects update atomically.';
