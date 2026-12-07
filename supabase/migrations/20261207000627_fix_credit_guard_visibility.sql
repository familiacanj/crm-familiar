-- Deferred integrity validation must not depend on the current user's RLS
-- visibility after a role change. The trigger function uses a fixed search
-- path, is not an API endpoint, and remains unavailable to client roles.
alter function public.guard_confirmed_family_credit() security definer;
revoke all on function public.guard_confirmed_family_credit() from public,anon,authenticated;
