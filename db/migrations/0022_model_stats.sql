-- Live numbers for the model card page (/model): how the released model does
-- on real searches, next to its test-set numbers.
--
-- upload_log stays server-only (0002, 0004). This function is the one public
-- window into it, and returns only totals per model version over the last
-- p_days: no row, place, time or confidence of any single search. A version
-- with fewer than 5 searches is left out, so a total can't describe one
-- person's search.

create or replace function model_stats(p_days integer default 30)
returns table (
    model_version  text,
    searches       integer,
    answered       integer,
    rated          integer,
    thumbs_up      integer,
    p50_latency_ms integer,
    p95_latency_ms integer
)
language sql stable
security definer
set search_path = public, pg_temp
as $$
    select u.model_version,
           count(*)::int,
           count(*) filter (where not u.abstained)::int,
           count(u.feedback)::int,
           count(*) filter (where u.feedback)::int,
           (percentile_cont(0.5) within group (order by u.latency_ms))::int,
           (percentile_cont(0.95) within group (order by u.latency_ms))::int
    from upload_log u
    where u.created_at >= now() - make_interval(days => least(greatest(p_days, 1), 365))
    group by u.model_version
    having count(*) >= 5
    order by max(u.created_at) desc
$$;

revoke all on function model_stats(integer) from public;
grant execute on function model_stats(integer) to anon, authenticated, service_role;
