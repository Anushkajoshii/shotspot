-- Feed: one card per title, always with a place to show on a map.
--
-- Testers saw the same film several times (once per place, including a
-- city-level row like "Mumbai, India" next to the exact spot) and cards with
-- no map at all (new titles with no known filming place, and new places with
-- no titles yet). Now:
--   * each film or series appears once, at its best place: an exact spot
--     before an area, an area before a whole city;
--   * the subtitle says how many more places it was filmed at;
--   * titles without a place and places without a title are left out
--     (they're still on Explore);
--   * public events are unchanged.
-- Same signature and columns as before, so the web app needs no new fields.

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
    select r.item_kind, r.item_id, r.title, r.subtitle, r.production_type, r.place_id,
           r.production_id, r.lat, r.lon, r.poster_url, r.added_at, r.source, r.source_url
    from (
    select items.*,
           array_position(array['shot', 'event'], items.item_kind) as rank,
           row_number() over (
               partition by items.added_at, items.city
               order by array_position(array['shot', 'event'], items.item_kind),
                        items.item_id desc) as turn
    from (
        -- One row per title: its best place, and how many other places.
        select 'shot'::text, b.shot_id, b.title,
               (case when b.place_name = b.city then b.city || ', ' || b.country
                     else b.place_name || ', ' || b.city end)
               || case when b.more = 1 then ' · 1 more place'
                       when b.more > 1 then ' · ' || b.more || ' more places'
                       else '' end,
               b.type, b.place_id, b.production_id, b.lat, b.lon, b.poster_url,
               b.added_at, b.source, b.source_url, b.city
        from (
            select distinct on (pr.id)
                   s.id as shot_id, pr.id as production_id, pr.title, pr.type, pr.poster_url,
                   p.id as place_id, p.name as place_name, p.city, p.country,
                   st_y(p.geom::geometry) as lat, st_x(p.geom::geometry) as lon,
                   s.added_at, s.source, s.source_url,
                   -- other places for this title, not counting city-level
                   -- rows when the title has exact spots or areas
                   (select count(distinct p2.id) - 1
                    from shots s2 join places p2 on p2.id = s2.place_id
                    where s2.production_id = pr.id and s2.status = 'live'
                      and (p2.precision <> 'city' or not exists (
                          select 1 from shots s3 join places p3 on p3.id = s3.place_id
                          where s3.production_id = pr.id and s3.status = 'live'
                            and p3.precision <> 'city'))) as more
            from shots s
            join places p on p.id = s.place_id
            join productions pr on pr.id = s.production_id
            where s.status = 'live' and s.added_at >= since and (kind is null or kind = 'shot')
            order by pr.id,
                     array_position(array['spot', 'area', 'city'], p.precision),
                     s.added_at desc, s.id desc
        ) b
        union all
        select 'event', e.id, pe.name, e.event_type || ' at ' || p.name, null,
               p.id, null, st_y(p.geom::geometry), st_x(p.geom::geometry),
               null, e.added_at, e.source, e.source_url, p.city
        from public_events e
        join places p on p.id = e.place_id
        join people pe on pe.id = e.person_id
        where e.added_at >= since and e.event_date <= current_date - 30
          and (kind is null or kind = 'event')
    ) items (item_kind, item_id, title, subtitle, production_type, place_id, production_id,
             lat, lon, poster_url, added_at, source, source_url, city)
    ) r
    -- Newest first; within one load, cities take turns, titles before events.
    order by r.added_at desc, r.turn, r.rank, r.city nulls last, r.item_id desc
    limit max_results;
end;
$$;

revoke all on function feed(integer, text, integer) from public;
grant execute on function feed(integer, text, integer) to anon, authenticated, service_role;
