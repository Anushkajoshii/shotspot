-- ShotSpot core tables.
-- Every content table records when it was added (added_at), where it came
-- from (source) and a link to check it (source_url).

create extension if not exists postgis;
create extension if not exists vector;

-- Places: real-world filming locations ---------------------------------------
create table if not exists places (
    id               bigint generated always as identity primary key,
    name             text not null,
    wikidata_qid     text unique,
    city             text not null,
    country          text not null,
    geom             geography(Point, 4326) not null,
    precision        text not null default 'spot'
                     check (precision in ('city', 'area', 'spot')),
    commons_category text,
    popularity       integer not null default 0,
    added_at         timestamptz not null default now(),
    source           text not null,
    source_url       text
);
create index if not exists places_geom_idx on places using gist (geom);
create index if not exists places_city_idx on places (city);
create index if not exists places_added_idx on places (added_at desc);

-- Productions: films, series, music videos, YouTube videos ---------------------
create table if not exists productions (
    id            bigint generated always as identity primary key,
    title         text not null,
    type          text not null check (type in ('film', 'series', 'music_video', 'youtube')),
    year          smallint,
    tmdb_id       integer,
    wikidata_qid  text unique,
    imdb_id       text,
    youtube_id    text,
    poster_url    text,
    added_at      timestamptz not null default now(),
    source        text not null,
    source_url    text,
    unique (type, tmdb_id)
);
create index if not exists productions_added_idx on productions (added_at desc);
create index if not exists productions_title_idx on productions using gin (to_tsvector('simple', title));

-- People: actors, singers, directors -------------------------------------------
create table if not exists people (
    id            bigint generated always as identity primary key,
    name          text not null,
    wikidata_qid  text unique,
    tmdb_id       integer unique,
    added_at      timestamptz not null default now(),
    source        text not null,
    source_url    text
);

create table if not exists production_people (
    production_id bigint not null references productions (id) on delete cascade,
    person_id     bigint not null references people (id) on delete cascade,
    role          text not null check (role in ('actor', 'singer', 'director')),
    primary key (production_id, person_id, role)
);
create index if not exists production_people_person_idx on production_people (person_id);

-- Shots: one production filmed at one place --------------------------------------
create table if not exists shots (
    id            bigint generated always as identity primary key,
    production_id bigint not null references productions (id) on delete cascade,
    place_id      bigint not null references places (id) on delete cascade,
    scene_note    text,
    episode       text,
    timestamp_s   integer check (timestamp_s >= 0),
    confidence    real not null default 1.0 check (confidence between 0 and 1),
    status        text not null default 'live'
                  check (status in ('live', 'pending_review', 'rejected')),
    added_at      timestamptz not null default now(),
    source        text not null,
    source_url    text,
    unique nulls not distinct (production_id, place_id, episode, timestamp_s)
);
create index if not exists shots_place_idx on shots (place_id) where status = 'live';
create index if not exists shots_production_idx on shots (production_id) where status = 'live';
create index if not exists shots_added_idx on shots (added_at desc);

-- Public events: premieres, concerts, festivals ---------------------------------
-- Only events at least 30 days old are ever shown (see the trail functions).
create table if not exists public_events (
    id          bigint generated always as identity primary key,
    person_id   bigint not null references people (id) on delete cascade,
    place_id    bigint not null references places (id) on delete cascade,
    event_type  text not null check (event_type in ('premiere', 'concert', 'festival')),
    event_date  date not null,
    added_at    timestamptz not null default now(),
    source      text not null,
    source_url  text
);

-- Photos: freely licensed reference photos of places -----------------------------
create table if not exists photos (
    id          bigint generated always as identity primary key,
    place_id    bigint not null references places (id) on delete cascade,
    url         text not null,
    author      text not null,
    licence     text not null,
    licence_url text,
    commons_id  bigint unique,
    added_at    timestamptz not null default now(),
    source      text not null default 'commons',
    source_url  text
);
create index if not exists photos_place_idx on photos (place_id);

-- Submissions: "I know a spot!" from users, waiting for review -------------------
create table if not exists submissions (
    id              bigint generated always as identity primary key,
    user_id         uuid references auth.users (id) on delete set null,
    production_text text not null check (char_length(production_text) between 1 and 200),
    place_text      text not null check (char_length(place_text) between 1 and 200),
    link            text check (link is null or link ~* '^https?://'),
    note            text check (note is null or char_length(note) <= 1000),
    status          text not null default 'pending'
                    check (status in ('pending', 'accepted', 'rejected')),
    added_at        timestamptz not null default now()
);

-- Upload log: how the model did on real uploads. No image, no GPS, ever. ---------
create table if not exists upload_log (
    id             uuid primary key default gen_random_uuid(),
    model_version  text not null,
    top1_place_id  bigint references places (id) on delete set null,
    confidence     real,
    abstained      boolean not null,
    latency_ms     integer,
    feedback       boolean,
    created_at     timestamptz not null default now()
);
create index if not exists upload_log_created_idx on upload_log (created_at desc);

-- Saves and follows: a signed-in user's bucket list and follows ------------------
create table if not exists saves (
    user_id    uuid not null references auth.users (id) on delete cascade,
    place_id   bigint not null references places (id) on delete cascade,
    visited    boolean not null default false,
    created_at timestamptz not null default now(),
    primary key (user_id, place_id)
);

create table if not exists follows (
    id            bigint generated always as identity primary key,
    user_id       uuid not null references auth.users (id) on delete cascade,
    production_id bigint references productions (id) on delete cascade,
    person_id     bigint references people (id) on delete cascade,
    city          text,
    created_at    timestamptz not null default now(),
    check (num_nonnulls(production_id, person_id, city) = 1),
    unique nulls not distinct (user_id, production_id, person_id, city)
);
