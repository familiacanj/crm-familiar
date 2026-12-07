-- Manager-recorded cash receipt uses the same atomic decision flow. If a
-- pending request is identified, confirm it instead of creating a duplicate.
create or replace function public.record_direct_family_contribution(
  p_family_id text,p_manager_id text,p_contributor_id text,p_amount numeric,
  p_description text,p_key text,p_pending_id uuid default null
) returns public.pending_family_contributions
language plpgsql security definer set search_path=pg_catalog,public as $$
declare v public.pending_family_contributions%rowtype; v_created boolean := false;
begin
  if not exists(select 1 from public.family_memberships where family_id=p_family_id and user_id=p_manager_id and role in ('owner','admin')) then
    raise exception 'Apenas administradores podem registrar recebimentos' using errcode='42501';
  end if;
  if p_amount is null or p_amount <= 0 then raise exception 'Valor invalido' using errcode='22023'; end if;
  if p_pending_id is not null then
    select * into v from public.pending_family_contributions where contribution_id=p_pending_id and family_id=p_family_id for update;
    if not found or v.contributor_id <> p_contributor_id or v.amount <> round(p_amount,2) then
      raise exception 'A pendencia nao corresponde ao recebimento' using errcode='22023';
    end if;
  else
    if length(btrim(coalesce(p_key,'')))=0 or length(btrim(coalesce(p_description,'')))=0 then
      raise exception 'Dados invalidos' using errcode='22023';
    end if;
    select * into v from public.pending_family_contributions
      where family_id=p_family_id and contributor_id=p_contributor_id and idempotency_key='direct:'||btrim(p_key) for update;
    if found then
      if v.amount <> round(p_amount,2) or v.description <> btrim(p_description) then
        raise exception 'Chave ja utilizada com dados diferentes' using errcode='23505';
      end if;
    else
      v := public.request_family_contribution(p_family_id,p_contributor_id,p_amount,
        (clock_timestamp() at time zone 'America/Sao_Paulo')::date,p_description,'direct:'||btrim(p_key));
      v_created := true;
    end if;
  end if;
  -- The manager initiated a new direct receipt; do not misattribute its event
  -- to the contributor. A matched member request retains its original actor.
  if p_pending_id is null and v_created and v.status = 'pending' then
    update public.contribution_events set actor_id=p_manager_id
      where contribution_id=v.contribution_id and event_type='requested';
  end if;
  return public.decide_family_contribution(p_family_id,p_manager_id,v.contribution_id,'confirmed',null);
end $$;
revoke all on function public.record_direct_family_contribution(text,text,text,numeric,text,text,uuid) from public,anon,authenticated;
grant execute on function public.record_direct_family_contribution(text,text,text,numeric,text,text,uuid) to service_role;

