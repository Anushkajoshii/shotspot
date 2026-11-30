-- Feed order: when many things arrive in one load they share the same
-- added_at, so show shots first (the interesting part), then events,
-- productions and places, instead of alphabetical by kind.
-- Also: a city-level shot reads "Seoul, South Korea", not "Seoul, Seoul".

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
        select 'shot', s.id, pr.title,
               case when p.name = p.city then p.city || ', ' || p.country
                    else p.name || ', ' || p.city end,
               pr.type,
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
    ) items (item_kind, item_id, title, subtitle, production_type, place_id, production_id,
             lat, lon, poster_url, added_at, source, source_url)
    -- Rows added in the same run share one timestamp, so break ties by what is
    -- most interesting to see first: shots, then events, productions, places.
    order by items.added_at desc,
             array_position(array['shot', 'event', 'production', 'place'], items.item_kind),
             items.item_id desc
    limit max_results;
end;
$$;
