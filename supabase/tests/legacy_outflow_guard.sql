-- Run only in an isolated Supabase environment, never production.
-- This transaction creates no lasting records.
begin;
set local role service_role;
do $$
begin
  begin
    insert into public.personal_family_transfers(direction) values ('family_to_personal');
    raise exception 'reverse transfer unexpectedly accepted';
  exception when check_violation then
    if sqlerrm not like 'Transferências do caixa familiar%' then raise; end if;
  end;
  begin
    insert into public.family_financial_movements(kind) values ('family_to_personal_transfer');
    raise exception 'reverse movement unexpectedly accepted';
  exception when check_violation then
    if sqlerrm not like 'Transferências do caixa familiar%' then raise; end if;
  end;
  begin
    insert into public.family_reimbursement_payments default values;
    raise exception 'reimbursement unexpectedly accepted';
  exception when check_violation then
    if sqlerrm not like 'Reembolsos pelo caixa familiar%' then raise; end if;
  end;
end $$;
rollback;
