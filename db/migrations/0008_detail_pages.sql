-- Read functions for the Explore, place, title and star pages.
--
-- Same rules as 0005: they run as the caller (Row Level Security applies,
-- so only live shots and 30+ day old events are ever visible), inputs are
-- checked, results are capped, and search_path is fixed.

-- Explore: every city with how many places and live shots it has.
create or replace function explore_cities()
returns table (
    city    text,
    country text,
    places  integer,
    shots   integer,
    lat     double precision,
    lon     double precision
)
language sql stable
set search_path = public, extensions, pg_temp
as $$
    select p.city, min(p.country),
           count(distinct p.id)::int,
           count(s.id)::int,
           avg(st_y(p.geom::geometry)), avg(st_x(p.geom::geometry))
    from places p
    left join shots s on s.place_id = p.id and s.status = 'live'
    group by p.city
    order by count(s.id) desc, p.city
    limit 100
$$;

-- One place: its details, credited photo, everything filmed there, and the
-- most popular other places within 5 km. Null if there is no such place.
create or replace function place_detail(p_place_id bigint)
returns jsonb
language sql stable
set search_path = public, extensions, pg_temp
as $$
    select jsonb_build_object(
        'id', p.id,
        'name', p.name,
        'city', p.city,
        'country', p.country,
        'lat', st_y(p.geom::geometry),
        'lon', st_x(p.geom::geometry),
        'precision', p.precision,
        'popularity', p.popularity,
        'wikidata_qid', p.wikidata_qid,
        'source_url', p.source_url,
        'photo', (
            select jsonb_build_object('url', ph.url, 'author', ph.author, 'licence', ph.licence,
                                      'licence_url', ph.licence_url, 'source_url', ph.source_url)
            from photos ph where ph.place_id = p.id
            order by ph.id limit 1
        ),
        'productions', coalesce((
            select jsonb_agg(x order by x.year desc nulls last, x.title)
            from (
                select distinct on (pr.id) pr.id, pr.title, pr.type, pr.year, pr.poster_url,
                       s.scene_note
                from shots s join productions pr on pr.id = s.production_id
                where s.place_id = p.id and s.status = 'live'
                order by pr.id, s.id
                limit 200
            ) x
        ), '[]'::jsonb),
        'nearby', coalesce((
            select jsonb_agg(n order by n.distance_m)
            from (
                select o.id, o.name, o.city, round(st_distance(o.geom, p.geom))::int as distance_m
                from places o
                where o.id <> p.id and st_dwithin(o.geom, p.geom, 5000)
                order by o.popularity desc, o.id
                limit 6
            ) n
        ), '[]'::jsonb)
    )
    from places p
    where p.id = p_place_id
$$;

-- One film, series or video: its details and up to 24 credited people.
create or replace function production_detail(p_production_id bigint)
returns jsonb
language sql stable
set search_path = public, extensions, pg_temp
as $$
    select jsonb_build_object(
        'id', pr.id,
        'title', pr.title,
        'type', pr.type,
        'year', pr.year,
        'poster_url', pr.poster_url,
        'imdb_id', pr.imdb_id,
        'wikidata_qid', pr.wikidata_qid,
        'youtube_id', pr.youtube_id,
        'source_url', pr.source_url,
        'people', coalesce((
            select jsonb_agg(c order by c.ord, c.name)
            from (
                select pe.id, pe.name, pp.role,
                       array_position(array['director', 'actor', 'singer'], pp.role) as ord
                from production_people pp join people pe on pe.id = pp.person_id
                where pp.production_id = pr.id
                order by array_position(array['director', 'actor', 'singer'], pp.role), pe.name
                limit 24
            ) c
        ), '[]'::jsonb)
    )
    from productions pr
    where pr.id = p_production_id
$$;

-- One person: their name and up to 100 productions, newest first.
create or replace function person_detail(p_person_id bigint)
returns jsonb
language sql stable
set search_path = public, extensions, pg_temp
as $$
    select jsonb_build_object(
        'id', pe.id,
        'name', pe.name,
        'wikidata_qid', pe.wikidata_qid,
        'source_url', pe.source_url,
        'productions', coalesce((
            select jsonb_agg(x order by x.year desc nulls last, x.title)
            from (
                select pr.id, pr.title, pr.type, pr.year, pr.poster_url,
                       string_agg(pp.role, ', ' order by pp.role) as role
                from production_people pp join productions pr on pr.id = pp.production_id
                where pp.person_id = pe.id
                group by pr.id
                order by pr.year desc nulls last, pr.title
                limit 100
            ) x
        ), '[]'::jsonb)
    )
    from people pe
    where pe.id = p_person_id
$$;

revoke all on function
    explore_cities(), place_detail(bigint), production_detail(bigint), person_detail(bigint)
from public;
grant execute on function
    explore_cities(), place_detail(bigint), production_detail(bigint), person_detail(bigint)
to anon, authenticated, service_role;
