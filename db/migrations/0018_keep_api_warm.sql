-- Keep the model API warm in Indian daytime, from the database's own scheduler.
--
-- The API runs on Render's free plan (ADR-021), which sleeps after 15 idle
-- minutes; waking takes up to about two minutes. A GitHub Actions schedule was meant to
-- ping it every 10 minutes, but GitHub ran it only about twice a day. Supabase's
-- pg_cron runs on time, and pg_net makes the call without blocking.
--
-- Every 10 minutes from 03:00 to 16:59 UTC (08:30 to 22:29 IST), GET /health.
-- That keeps it awake about 14 hours a day, ~430 of Render's 750 free hours a month.
-- /health stores nothing and is not a search, so it never reaches the upload log.
-- Only where both extensions exist (Supabase); a plain PostGIS (CI) skips it.

do $$
begin
    if exists (select 1 from pg_available_extensions where name = 'pg_cron')
       and exists (select 1 from pg_available_extensions where name = 'pg_net') then
        create extension if not exists pg_cron;
        create extension if not exists pg_net;
        perform cron.unschedule(jobid) from cron.job where jobname = 'keep-api-warm';
        perform cron.schedule(
            'keep-api-warm',
            '*/10 3-16 * * *',
            $job$
            select net.http_get(
                url := 'https://shotspot-api.onrender.com/health',
                timeout_milliseconds := 30000
            )
            $job$
        );
    else
        raise notice 'pg_cron or pg_net not available: keep-warm not scheduled';
    end if;
end
$$;
