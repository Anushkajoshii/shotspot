-- Photos people choose to give us for training (api/kept.py).
--
-- upload_log.kept says the photo for that search is in the private
-- kept_uploads bucket. The bucket is not public and has no policies, so only
-- the server's service key can read or write it; visitors can't list or open
-- anything. Each photo is at most 1280 px JPEG with no EXIF, deleted after
-- 180 days or when the person asks.
alter table upload_log add column if not exists kept boolean not null default false;
-- Where the person says a kept photo really is (the label for training).
alter table upload_log add column if not exists place_hint text
  check (place_hint is null or char_length(place_hint) between 2 and 120);
create index if not exists upload_log_kept_idx on upload_log (created_at) where kept;

do $$
begin
  if to_regclass('storage.buckets') is not null then
    insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
    values ('kept_uploads', 'kept_uploads', false, 2097152, array['image/jpeg'])
    on conflict (id) do update
      set public = false, file_size_limit = 2097152, allowed_mime_types = array['image/jpeg'];
  end if;
end $$;
