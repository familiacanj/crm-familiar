-- Ownership alone is insufficient: an owner must also belong to the family
-- named on a personal planning row. Keep guardian SELECT policies separate.
drop policy if exists personal_financial_items_owner_only on public.personal_financial_items;
create policy personal_financial_items_owner_only on public.personal_financial_items for all to authenticated
  using (owner_user_id=(select auth.uid())::text and exists (
    select 1 from public.family_memberships m where m.family_id=personal_financial_items.family_id and m.user_id=(select auth.uid())::text))
  with check (owner_user_id=(select auth.uid())::text and exists (
    select 1 from public.family_memberships m where m.family_id=personal_financial_items.family_id and m.user_id=(select auth.uid())::text));
drop policy if exists personal_financial_entries_owner_only on public.personal_financial_entries;
create policy personal_financial_entries_owner_only on public.personal_financial_entries for all to authenticated
  using (owner_user_id=(select auth.uid())::text and exists (
    select 1 from public.family_memberships m where m.family_id=personal_financial_entries.family_id and m.user_id=(select auth.uid())::text))
  with check (owner_user_id=(select auth.uid())::text and exists (
    select 1 from public.family_memberships m where m.family_id=personal_financial_entries.family_id and m.user_id=(select auth.uid())::text));
