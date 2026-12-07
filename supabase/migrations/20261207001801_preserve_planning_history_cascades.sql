-- A planning item's parent cannot erase explicit historical entries.
alter table public.personal_financial_entries drop constraint personal_financial_entries_item_id_family_id_owner_user_id_fkey,
  add constraint personal_financial_entries_item_id_family_id_owner_user_id_fkey
  foreign key (item_id,family_id,owner_user_id) references public.personal_financial_items(item_id,family_id,owner_user_id) on delete restrict;
alter table public.goal_deposits drop constraint goal_deposits_goal_id_fkey,
  add constraint goal_deposits_goal_id_fkey foreign key (goal_id) references public.goals(goal_id) on delete restrict;
