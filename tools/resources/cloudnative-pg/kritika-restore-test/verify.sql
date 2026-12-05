\set ON_ERROR_STOP on
begin read only;

select datname, pg_get_userbyid(datdba), datacl::text
from pg_database
where datname = current_database();

select rolname, rolcanlogin, rolcreaterole, rolcreatedb, rolbypassrls
from pg_roles
where rolname in ('kritika', 'kritika_app', 'kritika_runner')
order by rolname;

select granted.rolname, member.rolname, grantor.rolname,
       membership.admin_option, membership.inherit_option, membership.set_option
from pg_auth_members membership
join pg_roles granted on granted.oid = membership.roleid
join pg_roles member on member.oid = membership.member
join pg_roles grantor on grantor.oid = membership.grantor
where granted.rolname in ('kritika', 'kritika_app', 'kritika_runner')
   or member.rolname in ('kritika', 'kritika_app', 'kritika_runner')
   or grantor.rolname in ('kritika', 'kritika_app', 'kritika_runner')
order by granted.rolname, member.rolname, grantor.rolname;

select extname, extversion from pg_extension order by extname;

select schemaname, tablename, policyname, roles::text, cmd, qual, with_check
from pg_policies
where schemaname = 'public'
order by tablename, policyname;

select table_name, grantee, privilege_type, is_grantable
from information_schema.role_table_grants
where table_schema = 'public' and grantee in ('kritika', 'kritika_app', 'kritika_runner')
order by table_name, grantee, privilege_type;

select 'index_chunks', count(*) from public.index_chunks
union all select 'repositories', count(*) from public.repositories
union all select 'reviews', count(*) from public.reviews
union all select 'runner_runs', count(*) from public.runner_runs
union all select 'schema_migrations', count(*) from public.schema_migrations
order by 1;

commit;
