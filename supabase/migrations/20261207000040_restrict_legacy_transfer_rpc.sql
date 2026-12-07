-- Only the manager-checked decision function may call the old ledger writer.
-- It is executable exclusively by service_role and validates family and role
-- before locking the request. Its fixed search_path is retained.
alter function public.decide_family_contribution(text,text,uuid,text,text) security definer;
revoke execute on function public.decide_family_contribution(text,text,uuid,text,text) from public,anon,authenticated;
grant execute on function public.decide_family_contribution(text,text,uuid,text,text) to service_role;
revoke execute on function public.record_personal_family_transfer(text,text,text,numeric,date,text,text)
  from public,anon,authenticated,service_role;
