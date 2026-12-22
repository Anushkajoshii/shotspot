-- Ask finds a film by any of its names (friends test, 22 December).
--
-- "K3G", "DDLJ" or a title in Hindi found nothing: a production had one title.
-- `aliases` holds the other names Wikidata lists (CC0, data_pipeline/aliases.py),
-- and ask_search compares with those too.
--
-- Same rules as 0009: runs as the caller, live shots only, inputs checked and
-- capped, wildcards escaped. Add-only: nothing is removed or renamed here.

create schema if not exists extensions;
grant usage on schema extensions to anon, authenticated, service_role;
create extension if not exists pg_trgm with schema extensions;

alter table productions add column if not exists aliases text[] not null default '{}';

-- Letters and digits only: "Munna Bhai M.B.B.S." and "munnabhai mbbs" are the
-- same name. The dot under Hindi letters (U+093C, ग़ or ग) is often left out when
-- typing, so it doesn't count either. Null when nothing is left, so it can never match everything.
create or replace function ask_key(value text)
returns text
language sql immutable
set search_path = public, pg_temp
as $$
    select nullif(
        regexp_replace(lower(normalize(left(coalesce(value, ''), 200), NFKC)),
                       U&'[[:punct:][:space:]\093C]+', '', 'g'), '')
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
    )
    select s.id, pr.id, pr.title, pr.type, pr.year, pr.poster_url,
           p.id, p.name, p.city, p.country,
           st_y(p.geom::geometry), st_x(p.geom::geometry), p.precision,
           s.scene_note, who.name, s.source_url
    from shots s
    join named n on n.pid = s.production_id
    join productions pr on pr.id = s.production_id
    join places p on p.id = s.place_id
    left join lateral (
        select pe.name
        from production_people pp join people pe on pe.id = pp.person_id
        where pp.production_id = pr.id and lower(pe.name) like person_pat
        order by length(pe.name)
        limit 1
    ) who on person_pat is not null
    where s.status = 'live'
      and (place_pat is null or lower(p.name) like place_pat)
      and (city_name is null or lower(p.city) = lower(city_name))
      and (p_type is null or pr.type = p_type)
      and (person_pat is null or who.name is not null)
    order by
      (prod_key is not null and n.exact) desc,
      (p.precision = 'spot') desc,
      p.popularity desc,
      s.id
    limit max_results;
end;
$$;

revoke all on function ask_key(text) from public;
grant execute on function ask_key(text) to anon, authenticated, service_role;
