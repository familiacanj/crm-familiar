-- Synthetic fixtures only; execute against the local database, never production.
begin;
insert into public.families(family_id,name,invite_code) values
  ('qa_rls_a','QA A','qa_rls_invite_a'), ('qa_rls_b','QA B','qa_rls_invite_b');
insert into public.profiles(user_id,email,name,family_id) values
  ('00000000-0000-4000-8000-000000000001','qa_owner_a@example.invalid','Owner A','qa_rls_a'),
  ('00000000-0000-4000-8000-000000000002','qa_member_a@example.invalid','Member A','qa_rls_a'),
  ('00000000-0000-4000-8000-000000000003','qa_owner_b@example.invalid','Owner B','qa_rls_b');
insert into public.categories(category_id,family_id,kind,name,icon) values
  ('qa_rls_cat_a','qa_rls_a','fixed','QA','tag'), ('qa_rls_cat_b','qa_rls_b','fixed','QA','tag');
insert into public.entries(family_id,year,month,ref_type,ref_id,value)
select f,extract(year from now() at time zone 'America/Sao_Paulo')::int,
  extract(month from now() at time zone 'America/Sao_Paulo')::int,'category',c,10
from (values ('qa_rls_a','qa_rls_cat_a'),('qa_rls_b','qa_rls_cat_b')) t(f,c);
insert into public.bill_payments(family_id,category_id,year,month)
select f,c,extract(year from now() at time zone 'America/Sao_Paulo')::int,
  extract(month from now() at time zone 'America/Sao_Paulo')::int
from (values ('qa_rls_a','qa_rls_cat_a'),('qa_rls_b','qa_rls_cat_b')) t(f,c);
set local role authenticated;
do $$
declare u text; f text; n integer; tbl text;
begin
  for u,f in values
    ('00000000-0000-4000-8000-000000000001','qa_rls_a'),
    ('00000000-0000-4000-8000-000000000002','qa_rls_a'),
    ('00000000-0000-4000-8000-000000000003','qa_rls_b')
  loop
    perform set_config('request.jwt.claim.sub',u,true);
    foreach tbl in array array['entries','bill_payments'] loop
      execute format('select count(*) from public.%I where family_id = $1',tbl) into n using f;
      if n <> 1 then raise exception 'same family read failed: %, %',u,tbl; end if;
      execute format('select count(*) from public.%I where family_id <> $1',tbl) into n using f;
      if n <> 0 then raise exception 'cross family read leaked: %, %',u,tbl; end if;
      begin execute format('delete from public.%I where family_id = $1',tbl) using f;
        raise exception 'direct delete unexpectedly allowed: %',tbl;
      exception when insufficient_privilege then null; end;
      begin execute format('update public.%I set family_id=family_id where family_id = $1',tbl) using f;
        raise exception 'direct update unexpectedly allowed: %',tbl;
      exception when insufficient_privilege then null; end;
    end loop;
    begin
      insert into public.entries(family_id,year,month,ref_type,ref_id,value)
      values(f,2099,1,'category','qa_extra',1);
      raise exception 'direct entry insert unexpectedly allowed';
    exception when insufficient_privilege then null; end;
    begin
      insert into public.bill_payments(family_id,category_id,year,month)
      values(f,'qa_extra',2099,1);
      raise exception 'direct payment insert unexpectedly allowed';
    exception when insufficient_privilege then null; end;
  end loop;
end $$;
rollback;
