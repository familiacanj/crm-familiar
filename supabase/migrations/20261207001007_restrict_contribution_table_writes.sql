-- Pending contribution state must change through the checked functions, not
-- unrestricted table writes by the backend's service role. These functions
-- are server-only; each validates membership or manager authority, and uses a
-- fixed search path. SELECT remains available to the scoped backend queries.
alter function public.request_family_contribution(text,text,numeric,date,text,text) security definer;
alter function public.record_direct_family_contribution(text,text,text,numeric,text,text,uuid) security definer;
revoke all on function public.request_family_contribution(text,text,numeric,date,text,text) from public,anon,authenticated;
revoke all on function public.record_direct_family_contribution(text,text,text,numeric,text,text,uuid) from public,anon,authenticated;
grant execute on function public.request_family_contribution(text,text,numeric,date,text,text) to service_role;
grant execute on function public.record_direct_family_contribution(text,text,text,numeric,text,text,uuid) to service_role;
revoke insert,update,delete,truncate,references,trigger on public.pending_family_contributions from public,anon,authenticated,service_role;
