-- Keep referenced financial records when deleting a family, membership or
-- category. Lifecycle and archival flows must explicitly preserve history.
alter table public.bill_payments drop constraint bill_payments_category_id_fkey,
  add constraint bill_payments_category_id_fkey foreign key (category_id) references public.categories(category_id) on delete restrict;
alter table public.personal_expense_transactions drop constraint personal_expense_transactions_category_id_fkey,
  add constraint personal_expense_transactions_category_id_fkey foreign key (category_id) references public.categories(category_id) on delete restrict;
alter table public.personal_income_transactions drop constraint personal_income_transactions_category_id_fkey,
  add constraint personal_income_transactions_category_id_fkey foreign key (category_id) references public.categories(category_id) on delete restrict;
alter table public.family_financial_movements drop constraint family_financial_movements_family_id_created_by_user_id_fkey,
  add constraint family_financial_movements_family_id_created_by_user_id_fkey foreign key (family_id,created_by_user_id) references public.family_memberships(family_id,user_id) on delete restrict;
alter table public.personal_expense_transactions drop constraint personal_expense_transactions_family_id_owner_user_id_fkey,
  add constraint personal_expense_transactions_family_id_owner_user_id_fkey foreign key (family_id,owner_user_id) references public.family_memberships(family_id,user_id) on delete restrict;
alter table public.personal_income_transactions drop constraint personal_income_transactions_family_id_owner_user_id_fkey,
  add constraint personal_income_transactions_family_id_owner_user_id_fkey foreign key (family_id,owner_user_id) references public.family_memberships(family_id,user_id) on delete restrict;
alter table public.personal_family_transfers drop constraint personal_family_transfers_family_id_owner_user_id_fkey,
  add constraint personal_family_transfers_family_id_owner_user_id_fkey foreign key (family_id,owner_user_id) references public.family_memberships(family_id,user_id) on delete restrict;
alter table public.family_reimbursements drop constraint family_reimbursements_family_id_requested_by_user_id_fkey,
  add constraint family_reimbursements_family_id_requested_by_user_id_fkey foreign key (family_id,requested_by_user_id) references public.family_memberships(family_id,user_id) on delete restrict;
alter table public.family_reimbursement_payments drop constraint family_reimbursement_payments_family_id_paid_by_user_id_fkey,
  add constraint family_reimbursement_payments_family_id_paid_by_user_id_fkey foreign key (family_id,paid_by_user_id) references public.family_memberships(family_id,user_id) on delete restrict;
