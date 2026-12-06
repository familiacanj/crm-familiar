-- Historical rows remain readable; legacy service-role RPCs must not create
-- unconfirmed cash credits. The current API uses dedicated operations.
revoke execute on function public.materialize_family_contributions(text,text,integer,integer)
  from public,anon,authenticated,service_role;
revoke execute on function public.record_family_financial_movement(text,text,text,numeric,date,text,text,text,text,boolean)
  from public,anon,authenticated,service_role;
