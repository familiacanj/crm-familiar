-- A family deletion must not remove financial records by a second cascade path.
alter table public.entries drop constraint entries_family_id_fkey,
  add constraint entries_family_id_fkey foreign key (family_id) references public.families(family_id) on delete restrict;
alter table public.bill_payments drop constraint bill_payments_family_id_fkey,
  add constraint bill_payments_family_id_fkey foreign key (family_id) references public.families(family_id) on delete restrict;
alter table public.family_financial_movements drop constraint family_financial_movements_family_id_fkey,
  add constraint family_financial_movements_family_id_fkey foreign key (family_id) references public.families(family_id) on delete restrict;
alter table public.personal_expense_transactions drop constraint personal_expense_transactions_family_id_fkey,
  add constraint personal_expense_transactions_family_id_fkey foreign key (family_id) references public.families(family_id) on delete restrict;
alter table public.personal_income_transactions drop constraint personal_income_transactions_family_id_fkey,
  add constraint personal_income_transactions_family_id_fkey foreign key (family_id) references public.families(family_id) on delete restrict;
alter table public.personal_family_transfers drop constraint personal_family_transfers_family_id_fkey,
  add constraint personal_family_transfers_family_id_fkey foreign key (family_id) references public.families(family_id) on delete restrict;
alter table public.family_reimbursements drop constraint family_reimbursements_family_id_fkey,
  add constraint family_reimbursements_family_id_fkey foreign key (family_id) references public.families(family_id) on delete restrict;
alter table public.family_reimbursement_payments drop constraint family_reimbursement_payments_family_id_fkey,
  add constraint family_reimbursement_payments_family_id_fkey foreign key (family_id) references public.families(family_id) on delete restrict;
