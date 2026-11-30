-- Least privilege for the website's public roles (anon, authenticated).
--
-- Supabase's default privileges hand every new table TRUNCATE, REFERENCES,
-- TRIGGER (and, on Postgres 17, MAINTAIN) to the public roles. The data API
-- can't use them, but TRUNCATE ignores Row Level Security, so the public
-- roles should never hold it. 0004 granted exactly what each role needs;
-- this takes away everything else.
--
-- PostGIS's spatial_ref_sys table has no Row Level Security and was writable
-- by the public roles through the data API: anyone could change or delete
-- the coordinate systems every map query relies on. It becomes read-only.

do $$
declare
    t text;
    extra text := 'truncate, references, trigger';
begin
    -- MAINTAIN only exists on Postgres 17+.
    if current_setting('server_version_num')::int >= 170000 then
        extra := extra || ', maintain';
    end if;
    -- Every table in public that this owner made (ours, plus the migration log).
    for t in select tablename from pg_tables where schemaname = 'public' and tableowner = current_user
    loop
        execute format('revoke %s on table public.%I from anon, authenticated', extra, t);
    end loop;
    -- Tables made later by this owner don't get those rights either.
    execute format('alter default privileges in schema public revoke %s on tables from anon, authenticated', extra);
end;
$$;

-- PostGIS reference table and views: readable, never writable, by the public
-- roles. They may belong to a Supabase-managed role; then warn instead of
-- failing, so the rest of the migrations still apply (see docs/database.md).
do $$
declare
    t text;
begin
    foreach t in array array['spatial_ref_sys', 'geometry_columns', 'geography_columns']
    loop
        if to_regclass('public.' || t) is not null then
            begin
                execute format(
                    'revoke insert, update, delete, truncate, references, trigger on table public.%I from anon, authenticated',
                    t);
            exception when insufficient_privilege then
                raise warning 'Could not make % read-only (owned by another role).', t;
            end;
        end if;
    end loop;
end;
$$;

-- On Supabase, spatial_ref_sys belongs to a Supabase-managed role, so the
-- revoke above can't take effect there, and the data API still accepts
-- writes to it with the PUBLIC key. A request guard closes that: the data API
-- (PostgREST) runs api_guard() before every request, and it refuses anything
-- but a read of the PostGIS reference tables. Every other request passes
-- straight through; the function only reads two request settings.
create or replace function public.api_guard()
returns void
language plpgsql stable
set search_path = ''
as $$
declare
    request_path   text := coalesce(current_setting('request.path', true), '');
    request_method text := upper(coalesce(current_setting('request.method', true), 'GET'));
begin
    if request_method not in ('GET', 'HEAD')
       and request_path ~* '^/(rest/v1/)?(spatial_ref_sys|geometry_columns|geography_columns)\y' then
        raise exception 'PostGIS reference data is read-only'
            using errcode = '42501', hint = 'Only reads are allowed on this table.';
    end if;
end;
$$;
revoke all on function public.api_guard() from public;
grant execute on function public.api_guard() to anon, authenticated, service_role;

-- Point the data API at the guard (Supabase's API role is "authenticator").
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticator') then
        alter role authenticator set pgrst.db_pre_request = 'public.api_guard';
        notify pgrst, 'reload config';
    end if;
end;
$$;
