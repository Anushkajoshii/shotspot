-- ask_search: the database half of POST /ask.
--
-- The API turns a question into filters (a title, a person, a place, a city,
-- a type) and calls this. Every answer comes from here, so ShotSpot never
-- says anything the database doesn't contain (ADR-009).
--
-- Same rules as 0005 and 0008: runs as the caller (the API calls it with the
-- PUBLIC key, so Row Level Security applies), live shots only, inputs checked
-- and capped, results capped, search_path fixed. Filter values are only ever
-- compared as text; % and _ inside them are escaped, so they can't widen a
-- search.

create or replace function ask_like(value text)
returns text
language sql immutable
set search_path = public, pg_temp
as $$
    select case
        when value is null or length(trim(value)) < 2 then null
        else '%' || replace(replace(replace(lower(left(trim(value), 100)), '\', '\\'), '%', '\%'), '_', '\_') || '%'
    end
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
    select s.id, pr.id, pr.title, pr.type, pr.year, pr.poster_url,
           p.id, p.name, p.city, p.country,
           st_y(p.geom::geometry), st_x(p.geom::geometry), p.precision,
           s.scene_note, who.name, s.source_url
    from shots s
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
      and (prod_pat is null or lower(pr.title) like prod_pat)
      and (place_pat is null or lower(p.name) like place_pat)
      and (city_name is null or lower(p.city) = lower(city_name))
      and (p_type is null or pr.type = p_type)
      and (person_pat is null or who.name is not null)
    order by
      (lower(pr.title) = lower(trim(coalesce(p_production, '')))) desc,
      (p.precision = 'spot') desc,
      p.popularity desc,
      s.id
    limit max_results;
end;
$$;

revoke all on function ask_like(text) from public;
revoke all on function ask_search(text, text, text, text, text, integer) from public;
grant execute on function ask_like(text) to anon, authenticated, service_role;
grant execute on function ask_search(text, text, text, text, text, integer)
    to anon, authenticated, service_role;
