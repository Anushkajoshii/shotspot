-- Frame-to-film links (build plan M21, ADR-031).
--
-- A visitor searches a film screenshot, the model names a spot with
-- confidence, and the visitor says which film it's from. That becomes a
-- *proposal* here, never a live link: only the review queue (make review)
-- turns one into a shot, and only after a person checks it.
--
-- Stored per proposal: the search's random id, the spot the model named, its
-- confidence and version, the title in the visitor's words, and the model's
-- numeric embedding of the frame. Never the image, never an IP address.
-- Server-only: no policy lets the website's roles read or write it.

create table if not exists frame_links (
    id             bigint generated always as identity primary key,
    upload_id      uuid not null unique,
    place_key      text not null check (length(place_key) between 1 and 100),
    model_version  text not null check (length(model_version) between 1 and 200),
    confidence     real not null check (confidence between 0 and 1),
    title_text     text not null check (length(title_text) between 2 and 200),
    embedding      real[] check (embedding is null or array_length(embedding, 1) <= 2048),
    status         text not null default 'pending'
                   check (status in ('pending', 'accepted', 'rejected')),
    production_id  bigint references productions (id) on delete set null,
    shot_id        bigint references shots (id) on delete set null,
    note           text check (note is null or length(note) <= 1000),
    created_at     timestamptz not null default now(),
    reviewed_at    timestamptz,
    -- An accepted proposal always names its title and its live link.
    check (status <> 'accepted' or (production_id is not null and shot_id is not null))
);

create index if not exists frame_links_pending on frame_links (created_at) where status = 'pending';

alter table frame_links enable row level security;
revoke all on frame_links from anon, authenticated;
