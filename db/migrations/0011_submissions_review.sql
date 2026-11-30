-- Add-a-spot and the review queue.
--
-- Visitors suggest spots through the API (POST /submit), which checks every
-- field, limits how often each visitor may send, and discards bots. Direct
-- inserts with the public key are switched off, so those limits can't be
-- skipped. Filming spots found in articles that don't match a known place
-- (data_pipeline/extract.py) join the same queue. Nothing here is public
-- until someone approves it with the review tool (make review).

alter table submissions
    add column if not exists city text check (city is null or char_length(city) <= 60),
    add column if not exists origin text not null default 'visitor'
        check (origin in ('visitor', 'article')),
    add column if not exists production_id bigint references productions (id) on delete set null,
    add column if not exists place_id bigint references places (id) on delete set null,
    add column if not exists reviewed_at timestamptz,
    add column if not exists review_note text check (review_note is null or char_length(review_note) <= 500);

-- The same article mention is queued once, however many weekly runs find it.
create unique index if not exists submissions_article_once
    on submissions (lower(production_text), lower(place_text), lower(coalesce(city, '')))
    where origin = 'article';
create index if not exists submissions_pending_idx on submissions (added_at) where status = 'pending';

-- Only the API (server key) writes submissions; visitors go through its checks.
revoke insert on submissions from anon, authenticated;
drop policy if exists "anyone can submit" on submissions;
