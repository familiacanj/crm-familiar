-- Recheck each affected period at transaction commit, using the same
-- wall-clock guards that run before each statement. This prevents a
-- transaction started before midnight from committing into a closed month.
create constraint trigger commit_guard_entries after insert or update or delete on public.entries
  deferrable initially deferred for each row execute function public.guard_budget_period();
create constraint trigger commit_guard_bill_payments after insert or update or delete on public.bill_payments
  deferrable initially deferred for each row execute function public.guard_budget_period();
create constraint trigger commit_guard_personal_entries after insert or update or delete on public.personal_financial_entries
  deferrable initially deferred for each row execute function public.guard_budget_period();
create constraint trigger commit_guard_goal_deposits after insert or update or delete on public.goal_deposits
  deferrable initially deferred for each row execute function public.guard_budget_period();
create constraint trigger commit_guard_personal_expenses after insert or update or delete on public.personal_expense_transactions
  deferrable initially deferred for each row execute function public.guard_dated_financial_period();
create constraint trigger commit_guard_personal_incomes after insert or update or delete on public.personal_income_transactions
  deferrable initially deferred for each row execute function public.guard_dated_financial_period();
create constraint trigger commit_guard_family_movements after insert or update or delete on public.family_financial_movements
  deferrable initially deferred for each row execute function public.guard_dated_financial_period();
create constraint trigger commit_guard_family_transfers after insert or update or delete on public.personal_family_transfers
  deferrable initially deferred for each row execute function public.guard_dated_financial_period();
