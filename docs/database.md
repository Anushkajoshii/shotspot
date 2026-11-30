# Database

ShotSpot's catalogue lives in Supabase (Postgres with PostGIS). The tables are
created by the files in [`db/migrations`](../db/migrations), applied in order
by `make db-migrate`. That command is safe to run any time: it only applies
files it hasn't applied before.

| File | What it adds |
|---|---|
| `0001_core_tables.sql` | places, productions, people, shots, public events, photos, submissions, upload log, saves, follows |
| `0002_row_level_security.sql` | who can read or write which rows |
| `0003_upload_log_place_key.sql` | the model's place key on each upload log row |
| `0004_role_grants.sql` | table access for Supabase's API roles |
| `0005_feed_explore_trails.sql` | the read functions below |
| `0006_feed_tie_order.sql` | feed shows shots first when many things arrive together; city-level shots name the country |
| `0007_feed_cities_take_turns.sql` | when many things arrive together, cities take turns in the feed |
| `0008_detail_pages.sql` | the functions behind the Explore, place, title and star pages |
| `0009_ask_search.sql` | `ask_search`, the database half of `POST /ask`: live spots matching a title, person, place, city or type |
| `0012_near_me.sql` | `nearby_places`: places with live filming spots around a point, exact spots first and city-level ones after, for the Near me page |
| `0011_submissions_review.sql` | add-a-spot: submissions get a city, an origin (visitor or article) and review fields; only the API may insert them |
| `0010_least_privilege.sql` | takes away rights the public roles never need (TRUNCATE, REFERENCES, TRIGGER) and blocks writes to PostGIS's reference tables (see below) |

## Filling it: the catalogue loader

`make db-load` copies the pipeline's output (places, productions, people,
credits, shots and photo credits) into these tables. It is safe to run any time:

- It checks every record first and skips anything that doesn't link up (a
  shot at an unknown place, a credit for an unknown person), printing how
  many and why. Nothing is guessed.
- It runs as **one transaction**: a run lands fully or not at all.
- It updates rows by their Wikidata or Commons ID instead of duplicating
  them, and never changes `added_at`, so the feed only shows what is new.
- Only people credited on a loaded production are stored.

`make db-load ARGS=--dry-run` checks the files without touching the database.

**Posters, cast and new releases (TMDB).** Run `make tmdb` before
`make db-load` and the loader also brings in:

- a TMDB id and poster link for every title it could match (by IMDb or
  Wikidata id; a film only matches a TMDB movie, a series only a TMDB show).
  Posters are links to TMDB's image server, never copies (ADR-011);
- films now in cinemas in India and Korea that Wikidata doesn't know yet,
  which show up in the feed as "New title";
- the top-billed cast and the directors. A TMDB person is treated as one of
  ours **only** when the name matches *and* both are credited on the same
  title; otherwise they're kept as separate people. Same name alone is
  never enough.

The token (`TMDB_API_KEY`, TMDB's "API Read Access Token") is sent as a
header, so it never appears in a URL, the cache or the logs. The website
shows TMDB's required notice in the footer.

**Spots from articles (`make extract`).** Reads the "Filming" and
"Production" sections of each title's English Wikipedia article and asks a
Groq model where in our five cities it was shot. The article is untrusted
data (ADR-009), so every answer has to pass six checks: an instruction-text
scan, Meta's Prompt Guard model (one suspicious chunk skips the article), a
prompt that marks the article as data, strict JSON output checked with
Pydantic, a quote that must appear word for word in the article and name the
place, and our five cities only. A spot goes live only if it matches a place
we already know with at least 80% confidence; the rest wait for review
(`status = 'pending_review'`, invisible to visitors), and grounded mentions
of places we don't know yet are kept in `unmatched.jsonl` for the review
queue. Each run reads the next batch of titles (new releases first, then
titles shot in India), so weekly runs work through the backlog. The Groq key
is only ever sent to `api.groq.com`.

**Today's data is mostly city-level.** Wikidata often records only "filmed in
Mumbai", so Near Me finds few exact spots yet. The TMDB and article
extraction steps of the weekly pipeline add exact spots.

## Functions the website calls

Near Me, Explore, trails and the "New on ShotSpot" feed don't need the model,
so the website calls these functions straight through Supabase with its
public key:

```js
const { data, error } = await supabase.rpc("nearby", { lat: 18.922, lon: 72.8347, radius_m: 2000 });
```

| Function | Returns | Limits |
|---|---|---|
| `nearby(lat, lon, radius_m = 2000, max_results = 50)` | Live shots within the radius, nearest first, then most popular. Each row has the place, distance in metres, and the production. | Radius 1 m to 50 km, at most 200 rows. Bad coordinates are an error. |
| `explore_area(min_lon, min_lat, max_lon, max_lat, max_results = 200)` | Places inside a map box, most popular first, each with up to 20 productions (`productions` is a JSON list). | At most 500 rows. The box must be the right way round. |
| `explore_city(city_name, max_results = 200)` | Same as above for one city. Letter case and outer spaces don't matter. | At most 500 rows. |
| `production_trail(p_production_id)` | Every live spot a film, series or video was shot at. | At most 500 rows. |
| `person_trail(p_person_id)` | Spots from a star's productions, plus their public events (premieres, concerts, festivals). | Events only once they are **at least 30 days old**. At most 500 rows. |
| `feed(days = 14, kind = null, max_results = 100)` | Everything added in the last `days` days, newest first: places, productions, live shots and old-enough events. `kind` picks one of `place`, `production`, `shot`, `event`. | 1 to 90 days, at most 200 rows. An unknown `kind` is an error. |

For the Explore pages (`0008`):

| Function | Returns | Limits |
|---|---|---|
| `explore_cities()` | Every city with its number of places and live scenes, and a centre point. | At most 100 cities. |
| `place_detail(p_place_id)` | One place as JSON: details, a credited photo, everything filmed there, and up to 6 popular places within 5 km. `null` if unknown. | Up to 200 productions. |
| `production_detail(p_production_id)` | One film, series or video as JSON, with up to 24 credited people (directors first). `null` if unknown. | |
| `person_detail(p_person_id)` | One person as JSON with up to 100 productions, newest first. `null` if unknown. | |

### PostGIS reference tables

PostGIS creates `spatial_ref_sys` (the coordinate systems every map query
uses) in the `public` schema, owned by a Supabase-managed role, without Row
Level Security. Through the data API the public key could change or delete
its rows. Because ShotSpot's migrations can't change that table's rights,
`0010` installs a **request guard**, `api_guard()`: the data API runs it
before every request, and it refuses anything except reads of
`spatial_ref_sys`, `geometry_columns` and `geography_columns`. Every other
request passes straight through. A test calls the guard with each request
method, and it was checked end to end against PostgREST.

### Why they are safe to expose

- **They run as the caller.** The website's visitor role still goes through
  Row Level Security, so shots waiting for review never show up, and events
  under 30 days old are hidden twice over: by the rules in `0002` and by the
  functions themselves.
- **Every input is checked and every answer is capped,** so nobody can ask
  for the whole database in one call.
- **The `search_path` is fixed,** so a function can't be tricked into
  calling someone else's look-alike function.
- **No personal data comes back.** The upload log, submissions and saves are
  not reachable through these functions.

### Tests

[`tests/test_db_functions.py`](../tests/test_db_functions.py) loads a few
sample spots into a real PostGIS database, calls each function as the
visitor role, and checks the order, the limits and the privacy rules. CI
runs it on every pull request. To run it on your machine:

```bash
docker run -d --name shotspot-pg -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:55432:5432 postgis/postgis:16-3.4
```

Then apply the migrations as the CI `migrations` job does, and run:

```bash
SHOTSPOT_TEST_DB_URL=postgresql://postgres@127.0.0.1:55432/postgres uv run pytest tests/test_db_functions.py
```
