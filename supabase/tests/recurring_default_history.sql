-- Local Supabase only, synthetic records; every operation rolls back.
begin;
insert into public.families(family_id,name,invite_code) values ('qa_rec_a','QA','qa_rec_a'),('qa_rec_b','QA','qa_rec_b');
insert into public.profiles(user_id,email,name,family_id) values
 ('00000000-0000-4000-8004-000000000001','qa_rec_a@example.invalid','QA A','qa_rec_a'),
 ('00000000-0000-4000-8004-000000000002','qa_rec_b@example.invalid','QA B','qa_rec_b');
insert into public.members(member_id,family_id,name,default_income) values ('qa_rec_member','qa_rec_a','QA',500);
insert into public.categories(category_id,family_id,kind,name,icon,default_value) values ('qa_rec_cat','qa_rec_a','fixed','QA','tag',280);
insert into public.personal_financial_items(item_id,family_id,owner_user_id,kind,name,default_value)
 values ('qa_rec_personal','qa_rec_a','00000000-0000-4000-8004-000000000001','income','QA',1000);
set local role service_role;
update public.members set default_income=600 where member_id='qa_rec_member';
update public.categories set default_value=350 where category_id='qa_rec_cat';
update public.personal_financial_items set default_value=2000 where item_id='qa_rec_personal';
update public.members set default_income=700 where member_id='qa_rec_member';
update public.categories set default_value=400 where category_id='qa_rec_cat';
update public.personal_financial_items set default_value=3000 where item_id='qa_rec_personal';
do $$
declare cutoff date := date_trunc('month',clock_timestamp() at time zone 'America/Sao_Paulo')::date;
begin
 if not exists(select 1 from public.recurring_default_history where family_id='qa_rec_a' and ref_type='member' and ref_id='qa_rec_member' and make_date(year,month,1)=cutoff-interval '1 month' and value=500) then raise exception 'member historical fallback changed'; end if;
 if not exists(select 1 from public.recurring_default_history where family_id='qa_rec_a' and ref_type='category' and ref_id='qa_rec_cat' and make_date(year,month,1)=cutoff-interval '1 month' and value=280) then raise exception 'category historical fallback changed'; end if;
 if not exists(select 1 from public.recurring_default_history where family_id='qa_rec_a' and ref_type='personal' and ref_id='qa_rec_personal' and make_date(year,month,1)=cutoff-interval '1 month' and value=1000) then raise exception 'personal historical fallback changed'; end if;
 if exists(select 1 from public.recurring_default_history where family_id='qa_rec_a' and make_date(year,month,1)>=cutoff) then raise exception 'open period captured'; end if;
 begin update public.recurring_default_history set value=999 where family_id='qa_rec_a'; raise exception 'history mutable'; exception when insufficient_privilege then null; end;
end $$;
set local role authenticated;
do $$
declare n int;
begin
 perform set_config('request.jwt.claim.sub','00000000-0000-4000-8004-000000000002',true);
 select count(*) into n from public.recurring_default_history where family_id='qa_rec_a';
 if n<>0 then raise exception 'cross-family or personal history leaked'; end if;
 perform set_config('request.jwt.claim.sub','00000000-0000-4000-8004-000000000001',true);
 select count(*) into n from public.recurring_default_history where family_id='qa_rec_a' and ref_type='personal';
 if n=0 then raise exception 'owner cannot read personal history'; end if;
end $$;
rollback;
