// Run with PGLITE_MODULE pointing to an installed @electric-sql/pglite entry.
// An isolated PostgreSQL engine; never connects to hosted databases.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
const { PGlite } = await import(process.env.PGLITE_MODULE);
const db = new PGlite();
try {
  await db.exec(`
    create role authenticated;
    create table public.profiles (
      user_id text primary key, email text not null unique,
      name text not null default '', family_id text, family_role text default 'member'
    );
    create table retained_finance (owner_id text references profiles(user_id), amount numeric);
    alter table profiles enable row level security;
    grant select on profiles to authenticated;
    create policy own_profile on profiles to authenticated
      using (user_id = current_setting('request.jwt.claim.sub', true));
    insert into profiles values ('old-id', 'same@example.test', 'Historical', 'old-family', 'owner');
    insert into retained_finance values ('old-id', 123);
  `);
  const before = (await db.query('select * from profiles')).rows;
  await assert.rejects(db.exec("insert into profiles(user_id,email) values ('new-id','same@example.test')"), /profiles_email_key/);
  const migration = await readFile(new URL('../../supabase/migrations/20261211170904_profiles_auth_identity.sql', import.meta.url), 'utf8');
  await db.exec(migration);
  await db.exec(migration); // safe to apply again
  assert.deepEqual((await db.query('select * from profiles')).rows, before);
  await db.exec("insert into profiles(user_id,email) values ('new-id','same@example.test')");
  await assert.rejects(db.exec("insert into profiles(user_id,email) values ('new-id','other@example.test')"), /profiles_pkey/);
  assert.deepEqual((await db.query('select * from retained_finance')).rows, [{owner_id:'old-id',amount:'123'}]);
  await db.exec("set role authenticated; set request.jwt.claim.sub = 'new-id'");
  assert.deepEqual((await db.query('select user_id,family_id,family_role from profiles')).rows,
    [{user_id:'new-id',family_id:null,family_role:'member'}]);
  await assert.rejects(db.exec("update profiles set family_role='owner'"), /permission denied/);
  await db.exec("set request.jwt.claim.sub = 'old-id'");
  assert.deepEqual((await db.query('select user_id,name from profiles')).rows, [{user_id:'old-id',name:'Historical'}]);
  console.log('PASS: collision reproduced; migration preserves rows, foreign keys, primary key, RLS and write denial; recreated identity isolated.');
} finally {
  await db.close();
}

