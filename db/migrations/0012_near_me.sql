-- Near Me: filming places around a point, for the list and the map.
--
-- One row per PLACE (not per shot), with how precisely we know where it is,
-- so the page can show exact spots with a distance and keep places known
-- only to the city level ("filmed in Mumbai") apart, without a misleading
-- distance. Only places with at least one live shot are returned.
--
-- Same rules as 0005: runs as the caller (Row Level Security applies),
-- inputs checked, radius and results capped, search_path fixed.

create or replace function nearby_places(
    p_lat double precision,
    p_lon double precision,
    radius_m double precision default 5000,
    max_results integer default 100
)
returns table (
    place_id    bigint,
    name        text,
    city        text,
    country     text,
    lat         double precision,
    lon         double precision,
    "precision" text,
    distance_m  double precision,
    popularity  integer,
    productions jsonb
)
language plpgsql stable
set search_path = public, extensions, pg_temp
as $$
declare
    here geography;
begin
    if p_lat is null or p_lon is null or p_lat not between -90 and 90
       or p_lon not between -180 and 180 then
        raise exception 'lat must be -90..90 and lon -180..180' using errcode = '22023';
    end if;
    radius_m := least(greatest(coalesce(radius_m, 5000), 100), 50000);  -- 100 m .. 50 km
    max_results := least(greatest(coalesce(max_results, 100), 1), 200);
    here := st_setsrid(st_makepoint(p_lon, p_lat), 4326)::geography;

    return query
    select p.id, p.name, p.city, p.country,
           st_y(p.geom::geometry), st_x(p.geom::geometry), p.precision,
           st_distance(p.geom, here), p.popularity, place_productions(p.id)
    from places p
    where st_dwithin(p.geom, here, radius_m)
      and exists (select 1 from shots s where s.place_id = p.id and s.status = 'live')
    order by (p.precision = 'city'), st_distance(p.geom, here), p.popularity desc, p.id
    limit max_results;
end;
$$;

revoke all on function nearby_places(double precision, double precision, double precision, integer)
    from public;
grant execute on function nearby_places(double precision, double precision, double precision, integer)
    to anon, authenticated, service_role;
