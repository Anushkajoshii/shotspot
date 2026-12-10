-- Coverage: how many reference photos the live recognition index holds for
-- each place (ADR-022).
--
-- On the Mumbai test set, a spot with 10 or more photos in the index is
-- recognised first time 85-92% of the time, and one with under 5 only about a
-- third of the time. The city map uses this number to say which spots photo
-- search really knows, instead of answering about the rest with false
-- confidence.
--
-- Written by `make coverage` from the released bundle, not by the catalogue
-- load, so a weekly load never resets it. Null means not counted yet.

alter table places add column if not exists index_photos integer
    check (index_photos is null or index_photos >= 0);

-- Adding a column changes explore_city's return type, so it is dropped and
-- created again (same arguments, same grants); everything else is as in 0005.
drop function if exists explore_city(text, integer);

create function explore_city(
    city_name text,
    max_results integer default 200
)
returns table (
    place_id     bigint,
    name         text,
    city         text,
    country      text,
    lat          double precision,
    lon          double precision,
    "precision"  text,
    popularity   integer,
    productions  jsonb,
    index_photos integer
)
language sql stable
set search_path = public, extensions, pg_temp
as $$
    select p.id, p.name, p.city, p.country,
           st_y(p.geom::geometry), st_x(p.geom::geometry),
           p.precision, p.popularity, place_productions(p.id), p.index_photos
    from places p
    where lower(p.city) = lower(trim(city_name))
    order by p.popularity desc, p.id
    limit least(greatest(coalesce(max_results, 200), 1), 500)
$$;

revoke all on function explore_city(text, integer) from public;
grant execute on function explore_city(text, integer) to anon, authenticated, service_role;
