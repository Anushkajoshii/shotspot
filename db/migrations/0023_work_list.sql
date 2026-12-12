-- The public work list (build plan M15, "Work list (gaps)"): what ShotSpot
-- still needs, so visitors can help.
--
--   thin   spots in the city with fewer than 10 photos in the live index,
--          fewest first: a spot with 10+ is recognised first time 85-92% of
--          the time, one with under 5 about a third (0019).
--   films  titles linked to the city but to no spot in it: "shot in Mumbai"
--          and nothing more precise yet.
--
-- Only public catalogue facts, and only live links. Nothing about visitors.

create or replace function work_list(p_city text default 'Mumbai')
returns json
language sql stable
security definer
set search_path = public, pg_temp
as $$
    select json_build_object(
        'thin', coalesce((
            select json_agg(t order by t.index_photos nulls first, t.popularity desc, t.name)
            from (
                select p.id, p.name, coalesce(p.index_photos, 0) as index_photos, p.popularity
                from places p
                where p.city = p_city and p.precision <> 'city'
                  and coalesce(p.index_photos, 0) < 10
                limit 400
            ) t
        ), '[]'::json),
        'films', coalesce((
            select json_agg(f order by f.year desc nulls last, f.title)
            from (
                select pr.id, pr.title, pr.type, pr.year
                from productions pr
                where exists (
                    select 1 from shots s join places p on p.id = s.place_id
                    where s.production_id = pr.id and s.status = 'live' and p.city = p_city
                )
                and not exists (
                    select 1 from shots s join places p on p.id = s.place_id
                    where s.production_id = pr.id and s.status = 'live' and p.city = p_city
                      and p.precision <> 'city'
                )
                limit 400
            ) f
        ), '[]'::json)
    )
$$;

revoke all on function work_list(text) from public;
grant execute on function work_list(text) to anon, authenticated, service_role;
