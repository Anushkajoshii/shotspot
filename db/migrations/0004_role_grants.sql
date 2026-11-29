-- Table access for Supabase's API roles.
-- Newer Supabase projects don't grant the API roles access to new tables
-- automatically, so we grant exactly what each role needs. Row Level Security
-- (0002) still decides WHICH rows each role sees.
--
--   anon           anyone using the website (public key)
--   authenticated  signed-in users
--   service_role   the model API and the weekly pipeline (server only)

grant usage on schema public to anon, authenticated, service_role;

-- Public catalogue: read only.
grant select on places, productions, people, production_people, shots, public_events, photos
  to anon, authenticated;

-- Anyone may suggest a spot; signed-in users can see their own suggestions.
grant insert on submissions to anon, authenticated;
grant select on submissions to authenticated;

-- A signed-in user's own bucket list and follows (RLS limits them to their rows).
grant select, insert, update, delete on saves, follows to authenticated;

-- Server side: full access to ShotSpot's tables (it bypasses RLS by design).
grant select, insert, update, delete on
  places, productions, people, production_people, shots, public_events, photos,
  submissions, upload_log, saves, follows
  to service_role;
grant usage, select on all sequences in schema public to service_role;
grant usage, select on sequence submissions_id_seq, follows_id_seq to anon, authenticated;

-- Never exposed through the API: the upload log (server only) and the migration log.
revoke all on upload_log from anon, authenticated;
revoke all on shotspot_migrations from anon, authenticated;
