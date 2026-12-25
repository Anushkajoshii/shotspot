-- Places by the names people use, and a better first photo (25 December).
--
-- 1. "Films shot at CST station" found nothing: Ask only looked for the words
--    inside a place's full official name. `places.aliases` holds the other
--    names (Wikidata, CC0, and a short hand-written list: data_pipeline/aliases.py).
-- 2. The Gateway of India's page opened with a photo of an inscription, because
--    the first photo on file was used. `photos.cover` marks a better one, chosen
--    by eye (api/covers.json); without one, the first photo is used as before.
--
-- Same rules as 0009 and 0025: runs as the caller, live shots only, inputs checked
-- and capped, wildcards escaped. Add-only: nothing is removed or renamed here.

alter table places add column if not exists aliases text[] not null default '{}';
alter table photos add column if not exists cover boolean not null default false;

-- A place's name without the words people add or leave out: "the", "station",
-- "Mumbai". Null when nothing is left, so it can never match everything.
create or replace function place_key(value text)
returns text
language sql immutable
set search_path = public, pg_temp
as $$
    select ask_key(regexp_replace(regexp_replace(
        lower(left(trim(coalesce(value, '')), 200)),
        '^the\s+', ''),
        '((,|\s)\s*(in\s+)?(mumbai|bombay)|\s+(railway\s+|local\s+|train\s+)?station)+$', ''))
$$;

create or replace function ask_search(
    p_production text default null,
    p_person text default null,
    p_place text default null,
    p_city text default null,
    p_type text default null,
    max_results integer default 20
)
returns table (
    shot_id       bigint,
    production_id bigint,
    title         text,
    type          text,
    year          smallint,
    poster_url    text,
    place_id      bigint,
    place_name    text,
    city          text,
    country       text,
    lat           double precision,
    lon           double precision,
    "precision"   text,
    scene_note    text,
    person_name   text,
    source_url    text
)
language plpgsql stable
set search_path = public, extensions, pg_temp
as $$
declare
    prod_pat   text := ask_like(p_production);
    prod_key   text := ask_key(p_production);
    person_pat text := ask_like(p_person);
    place_pat  text := ask_like(p_place);
    spot_key   text := ask_key(p_place);
    spot_core  text := place_key(p_place);
    city_name  text := nullif(left(trim(coalesce(p_city, '')), 60), '');
begin
    if p_type is not null and p_type not in ('film', 'series', 'music_video', 'youtube') then
        raise exception 'type must be film, series, music_video or youtube' using errcode = '22023';
    end if;
    -- A question with nothing to search for gets nothing (not "everything").
    if prod_pat is null and person_pat is null and place_pat is null and city_name is null then
        return;
    end if;
    max_results := least(greatest(coalesce(max_results, 20), 1), 50);

    return query
    with direct as (
        -- exact: the title or another name is what was asked for.
        -- A part of the title counts, as before. Other names must match whole,
        -- or from their start for 5 letters or more, so a short word inside
        -- some film's sixth name doesn't bring that film up.
        select pr.id as pid,
               coalesce(ask_key(pr.title) = prod_key, false)
               or exists (select 1 from unnest(pr.aliases) a where ask_key(a) = prod_key) as exact
        from productions pr
        where prod_pat is null
           or lower(pr.title) like prod_pat
           or ask_key(pr.title) = prod_key
           or (length(prod_key) >= 5 and starts_with(ask_key(pr.title), prod_key))
           or exists (
               select 1 from unnest(pr.aliases) a
               where ask_key(a) = prod_key
                  or (length(prod_key) >= 5 and starts_with(ask_key(a), prod_key)))
    ),
    -- Nothing has that name: the closest spelling, for longer names only
    -- ("Kabhi Khushi Kabhi Gham" is written "Kabhie" everywhere else).
    named as (
        select * from direct
        union all
        (select pr.id, false
         from productions pr
         cross join lateral (
             select max(similarity(ask_key(a), prod_key)) as score
             from unnest(array_append(pr.aliases, pr.title)) a
         ) near
         where length(prod_key) >= 8 and near.score >= 0.6
           and not exists (select 1 from direct)
         order by near.score desc, pr.id
         limit 1)
    ),
    -- exact: the place's name, or one of its other names, is what was asked for.
    spots_direct as (
        select pl.id as sid,
               coalesce(place_key(pl.name) = spot_core, false)
               or exists (select 1 from unnest(pl.aliases) a where place_key(a) = spot_core) as exact
        from places pl
        where place_pat is null
           or lower(pl.name) like place_pat
           -- "Bandra Worli Sea Link" for "Bandra–Worli Sea Link"
           or (length(spot_key) >= 4 and strpos(ask_key(pl.name), spot_key) > 0)
           -- "Dadar station" for "Dadar railway station"
           or place_key(pl.name) = spot_core
           -- "Gateway of India monument" holds the whole name
           or (length(ask_key(pl.name)) >= 7 and strpos(spot_key, ask_key(pl.name)) > 0)
           or exists (
               select 1 from unnest(pl.aliases) a
               where place_key(a) = spot_core
                  or (length(spot_core) >= 5 and starts_with(ask_key(a), spot_core)))
    ),
    -- No place has that name: the closest spelling ("Gatway of India").
    spots as (
        select * from spots_direct
        union all
        (select pl.id, false
         from places pl
         cross join lateral (
             select max(similarity(ask_key(a), spot_key)) as score
             from unnest(array_append(pl.aliases, pl.name)) a
         ) near
         where length(spot_key) >= 8 and near.score >= 0.6
           and not exists (select 1 from spots_direct)
         order by near.score desc, pl.id
         limit 1)
    )
    select s.id, pr.id, pr.title, pr.type, pr.year, pr.poster_url,
           p.id, p.name, p.city, p.country,
           st_y(p.geom::geometry), st_x(p.geom::geometry), p.precision,
           s.scene_note, who.name, s.source_url
    from shots s
    join named n on n.pid = s.production_id
    join productions pr on pr.id = s.production_id
    join places p on p.id = s.place_id
    join spots sp on sp.sid = p.id
    left join lateral (
        select pe.name
        from production_people pp join people pe on pe.id = pp.person_id
        where pp.production_id = pr.id and lower(pe.name) like person_pat
        order by length(pe.name)
        limit 1
    ) who on person_pat is not null
    where s.status = 'live'
      and (city_name is null or lower(p.city) = lower(city_name))
      and (p_type is null or pr.type = p_type)
      and (person_pat is null or who.name is not null)
    order by
      (prod_key is not null and n.exact) desc,
      (spot_core is not null and sp.exact) desc,
      (p.precision = 'spot') desc,
      p.popularity desc,
      s.id
    limit max_results;
end;
$$;

revoke all on function place_key(text) from public;
grant execute on function place_key(text) to anon, authenticated, service_role;

-- The same function as in 0008, with the cover first.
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
            order by ph.cover desc, ph.id limit 1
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
