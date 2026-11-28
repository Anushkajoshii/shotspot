-- Row Level Security.
-- The frontend uses the public anon key, so these rules are what actually
-- protect the data. The pipeline and API use the service-role key, which
-- skips RLS, and that key never leaves the server.

alter table places            enable row level security;
alter table productions       enable row level security;
alter table people            enable row level security;
alter table production_people enable row level security;
alter table shots             enable row level security;
alter table public_events     enable row level security;
alter table photos            enable row level security;
alter table submissions       enable row level security;
alter table upload_log        enable row level security;
alter table saves             enable row level security;
alter table follows           enable row level security;

-- Anyone can read the public catalogue.
create policy "public read" on places            for select using (true);
create policy "public read" on productions       for select using (true);
create policy "public read" on people            for select using (true);
create policy "public read" on production_people for select using (true);
create policy "public read" on photos            for select using (true);

-- Only reviewed shots are public.
create policy "public read live" on shots for select using (status = 'live');

-- Events only once they are at least 30 days old (privacy, ADR-010).
create policy "public read old events" on public_events
    for select using (event_date <= current_date - 30);

-- Anyone may suggest a spot, but it always starts as pending.
create policy "anyone can submit" on submissions
    for insert with check (
        status = 'pending' and (user_id is null or user_id = auth.uid())
    );
create policy "see own submissions" on submissions
    for select using (user_id is not null and user_id = auth.uid());

-- upload_log: no policies, so only the server (service role) can touch it.

-- A user's bucket list and follows belong to them alone.
create policy "own saves" on saves
    for all using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "own follows" on follows
    for all using (user_id = auth.uid()) with check (user_id = auth.uid());
