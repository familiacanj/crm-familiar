-- Local-only: verify backend role cannot execute old cash-credit RPCs.
begin;
set local role service_role;
do $$
begin
  begin
    perform public.materialize_family_contributions('qa','qa',2026,12);
    raise exception 'legacy materialization was executable';
  exception when insufficient_privilege then null; end;
  begin
    perform public.record_family_financial_movement('qa','qa','cash_contribution',10,current_date,'QA','qa',null,null,false);
    raise exception 'legacy cash credit was executable';
  exception when insufficient_privilege then null; end;
  begin
    perform public.record_personal_family_transfer('qa','qa','personal_to_family',10,current_date,'QA','qa');
    raise exception 'legacy immediate transfer was executable';
  exception when insufficient_privilege then null; end;
end $$;
rollback;
