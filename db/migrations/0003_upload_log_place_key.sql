-- The model API knows places by their stable key (usually a Wikidata QID),
-- so the upload log records that key too. top1_place_id stays for joins
-- once places are loaded into Supabase.
alter table upload_log add column if not exists top1_place_key text;
create index if not exists upload_log_place_key_idx on upload_log (top1_place_key);
