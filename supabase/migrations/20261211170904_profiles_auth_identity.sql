-- Auth identifies accounts by user_id. After an Auth account is removed and
-- recreated, a retained historical profile can have the same email and a
-- different user_id. Preserve both identities and all historical references;
-- never grant the recreated account ownership of the retained profile.
-- No rows, RLS policies, grants, primary keys or foreign keys are changed.
set lock_timeout = '5s';

alter table public.profiles drop constraint if exists profiles_email_key;
create index if not exists profiles_email_idx on public.profiles (email);

comment on column public.profiles.email is
  'Contact metadata from Auth; identity and authorization use user_id. Historical profiles may retain an email after an Auth account is recreated.';
