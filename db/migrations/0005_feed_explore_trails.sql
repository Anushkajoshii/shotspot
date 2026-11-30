-- Read functions for the website: Near Me, Explore, trails and the feed.
--
-- The website calls these straight through Supabase (POST /rest/v1/rpc/<name>)
-- with the public key, so no model API call is needed.
--
-- Safety rules every function follows:
--   * SECURITY INVOKER (the default): they run as the caller, so Row Level
--     Security still applies. Visitors only ever see live shots, and events
--     only once they are at least 30 days old (0002).
--   * Inputs are checked and every result is capped, so one call can't ask
--     the database for everything at once.
--   * search_path is fixed, so nobody can swap in their own functions.

-- Productions filmed at a place (live shots only), newest first, at most 20.
create or replace function place_productions(p_place_id bigint)
returns jsonb
language sql stable
set search_path = public, extensions, pg_temp
as $$
    select coalesce(jsonb_agg(x order by x.year desc nulls last, x.title), '[]'::jsonb)
    from (
        select distinct on (pr.id)
               pr.id, pr.title, pr.type, pr.year, pr.poster_url
        from shots s
        join productions pr on pr.id = s.production_id
        where s.place_id = p_place_id and s.status = 'live'
        order by pr.id
        limit 20
    ) x
$$;

-- Near Me: live shots within radius_m of a point, nearest first, then most popular.
create or replace function nearby(
    lat double precision,
    lon double precision,
    radius_m double precision default 2000,
    max_results integer default 50
)
returns table (
    shot_id       bigint,
    place_id      bigint,
    place_name    text,
    city          text,
    place_lat     double precision,
    place_lon     double precision,
    distance_m    double precision,
    popularity    integer,
    production_id bigint,
    title         text,
    type          text,
    year          smallint,
    poster_url    text,
    scene_note    text,
    episode       text
)
language plpgsql stable
set search_path = public, extensions, pg_temp
as $$
declare
    here geography;
begin
    if lat is null or lon is null or lat not between -90 and 90 or lon not between -180 and 180 then
        raise exception 'lat must be -90..90 and lon -180..180' using errcode = '22023';
    end if;
    radius_m := least(greatest(coalesce(radius_m, 2000), 1), 50000);  -- 1 m .. 50 km
    max_results := least(greatest(coalesce(max_results, 50), 1), 200);
    here := st_setsrid(st_makepoint(lon, lat), 4326)::geography;

    return query
    select s.id, p.id, p.name, p.city,
           st_y(p.geom::geometry), st_x(p.geom::geometry),
           st_distance(p.geom, here), p.popularity,
           pr.id, pr.title, pr.type, pr.year, pr.poster_url,
           s.scene_note, s.episode
    from places p
    join shots s on s.place_id = p.id and s.status = 'live'
    join productions pr on pr.id = s.production_id
    where st_dwithin(p.geom, here, radius_m)
    order by st_distance(p.geom, here), p.popularity desc, s.id
    limit max_results;
end;
$$;

-- Explore an area: places inside a map box, most popular first, with their productions.
create or replace function explore_area(
    min_lon double precision,
    min_lat double precision,
    max_lon double precision,
    max_lat double precision,
    max_results integer default 200
)
returns table (
    place_id    bigint,
    name        text,
    city        text,
    country     text,
    lat         double precision,
    lon         double precision,
    "precision"   text,
    popularity  integer,
    productions jsonb
)
language plpgsql stable
set search_path = public, extensions, pg_temp
as $$
begin
    if min_lon is null or min_lat is null or max_lon is null or max_lat is null
       or min_lat not between -90 and 90 or max_lat not between -90 and 90
       or min_lon not between -180 and 180 or max_lon not between -180 and 180
       or min_lat > max_lat or min_lon > max_lon then
        raise exception 'box must be min_lon <= max_lon and min_lat <= max_lat, in degrees'
            using errcode = '22023';
    end if;
    max_results := least(greatest(coalesce(max_results, 200), 1), 500);

    return query
    select p.id, p.name, p.city, p.country,
           st_y(p.geom::geometry), st_x(p.geom::geometry),
           p.precision, p.popularity, place_productions(p.id)
    from places p
    where p.geom && st_makeenvelope(min_lon, min_lat, max_lon, max_lat, 4326)::geography
    order by p.popularity desc, p.id
    limit max_results;
end;
$$;

-- Explore a city by name (any letter case), most popular first.
create or replace function explore_city(
    city_name text,
    max_results integer default 200
)
returns table (
    place_id    bigint,
    name        text,
    city        text,
    country     text,
    lat         double precision,
    lon         double precision,
    "precision"   text,
    popularity  integer,
    productions jsonb
)
language sql stable
set search_path = public, extensions, pg_temp
as $$
    select p.id, p.name, p.city, p.country,
           st_y(p.geom::geometry), st_x(p.geom::geometry),
           p.precision, p.popularity, place_productions(p.id)
    from places p
    where lower(p.city) = lower(trim(city_name))
    order by p.popularity desc, p.id
    limit least(greatest(coalesce(max_results, 200), 1), 500)
$$;

-- A production's trail: every live spot it was filmed at.
create or replace function production_trail(p_production_id bigint)
returns table (
    shot_id     bigint,
    place_id    bigint,
    place_name  text,
    city        text,
    country     text,
    lat         double precision,
    lon         double precision,
    "precision"   text,
    scene_note  text,
    episode     text,
    timestamp_s integer,
    source_url  text
)
language sql stable
set search_path = public, extensions, pg_temp
as $$
    select s.id, p.id, p.name, p.city, p.country,
           st_y(p.geom::geometry), st_x(p.geom::geometry), p.precision,
           s.scene_note, s.episode, s.timestamp_s, s.source_url
    from shots s
    join places p on p.id = s.place_id
    where s.production_id = p_production_id and s.status = 'live'
    order by p.city, s.episode nulls first, s.timestamp_s nulls last, s.id
    limit 500
$$;

-- A star's trail: places from their productions, plus public events that are
-- at least 30 days old (never where someone is right now).
create or replace function person_trail(p_person_id bigint)
returns table (
    kind          text,      -- 'shot', 'premiere', 'concert' or 'festival'
    place_id      bigint,
    place_name    text,
    city          text,
    country       text,
    lat           double precision,
    lon           double precision,
    production_id bigint,
    title         text,
    role          text,
    event_date    date,
    source_url    text
)
language sql stable
set search_path = public, extensions, pg_temp
as $$
    (
        select 'shot', p.id, p.name, p.city, p.country,
               st_y(p.geom::geometry), st_x(p.geom::geometry),
               pr.id, pr.title, pp.role, null::date, s.source_url
        from production_people pp
        join productions pr on pr.id = pp.production_id
        join shots s on s.production_id = pr.id and s.status = 'live'
        join places p on p.id = s.place_id
        where pp.person_id = p_person_id
        union all
        select e.event_type, p.id, p.name, p.city, p.country,
               st_y(p.geom::geometry), st_x(p.geom::geometry),
               null, null, null, e.event_date, e.source_url
        from public_events e
        join places p on p.id = e.place_id
        where e.person_id = p_person_id
          and e.event_date <= current_date - 30
    )
    order by 11 desc nulls last, 9, 3
    limit 500
$$;

-- New on ShotSpot: everything added in the last `days` days, newest first.
-- kind filters to one of 'place', 'production', 'shot' or 'event'.
create or replace function feed(
    days integer default 14,
    kind text default null,
    max_results integer default 100
)
returns table (
    item_kind     text,
    item_id       bigint,
    title         text,
    subtitle      text,
    production_type text,
    place_id      bigint,
    production_id bigint,
    lat           double precision,
    lon           double precision,
    poster_url    text,
    added_at      timestamptz,
    source        text,
    source_url    text
)
language plpgsql stable
set search_path = public, extensions, pg_temp
as $$
declare
    since timestamptz;
begin
    if kind is not null and kind not in ('place', 'production', 'shot', 'event') then
        raise exception 'kind must be place, production, shot or event' using errcode = '22023';
    end if;
    since := now() - make_interval(days => least(greatest(coalesce(days, 14), 1), 90));
    max_results := least(greatest(coalesce(max_results, 100), 1), 200);

    return query
    select * from (
        select 'place'::text, p.id, p.name, p.city || ', ' || p.country, null::text,
               p.id, null::bigint, st_y(p.geom::geometry), st_x(p.geom::geometry),
               null::text, p.added_at, p.source, p.source_url
        from places p
        where p.added_at >= since and (kind is null or kind = 'place')
        union all
        select 'production', pr.id, pr.title, pr.year::text, pr.type,
               null, pr.id, null, null, pr.poster_url, pr.added_at, pr.source, pr.source_url
        from productions pr
        where pr.added_at >= since and (kind is null or kind = 'production')
        union all
        select 'shot', s.id, pr.title, p.name || ', ' || p.city, pr.type,
               p.id, pr.id, st_y(p.geom::geometry), st_x(p.geom::geometry),
               pr.poster_url, s.added_at, s.source, s.source_url
        from shots s
        join places p on p.id = s.place_id
        join productions pr on pr.id = s.production_id
        where s.status = 'live' and s.added_at >= since and (kind is null or kind = 'shot')
        union all
        select 'event', e.id, pe.name, e.event_type || ' at ' || p.name, null,
               p.id, null, st_y(p.geom::geometry), st_x(p.geom::geometry),
               null, e.added_at, e.source, e.source_url
        from public_events e
        join places p on p.id = e.place_id
        join people pe on pe.id = e.person_id
        where e.added_at >= since and e.event_date <= current_date - 30
          and (kind is null or kind = 'event')
    ) items
    order by 11 desc, 1, 2
    limit max_results;
end;
$$;

-- Who may call them: the website (anon, signed-in) and the server.
revoke all on function
    place_productions(bigint),
    nearby(double precision, double precision, double precision, integer),
    explore_area(double precision, double precision, double precision, double precision, integer),
    explore_city(text, integer),
    production_trail(bigint),
    person_trail(bigint),
    feed(integer, text, integer)
from public;
grant execute on function
    place_productions(bigint),
    nearby(double precision, double precision, double precision, integer),
    explore_area(double precision, double precision, double precision, double precision, integer),
    explore_city(text, integer),
    production_trail(bigint),
    person_trail(bigint),
    feed(integer, text, integer)
to anon, authenticated, service_role;

-- Helps feed(): newest live shots and recent events.
create index if not exists public_events_added_idx on public_events (added_at desc);
create index if not exists people_added_idx on people (added_at desc);
