# The weekly update

Every Monday at 03:00 (India time) GitHub Actions runs
[`data_pipeline/weekly.py`](../data_pipeline/weekly.py) through
[`.github/workflows/weekly.yml`](../.github/workflows/weekly.yml). You can also
run it any time from GitHub → Actions → **Weekly update** → **Run workflow**,
or on your computer with `make pipeline`.

| Step | What it does |
|---|---|
| wikidata | New filming locations, titles and cast, asked fresh (not from the cache) |
| places | Merges them with the landmarks |
| tmdb | Posters, cast and films now in cinemas in India and Korea |
| extract | Filming spots from Wikipedia articles, the next 60 titles (Groq) |
| load | Everything into Supabase. New rows get `added_at = now`, which fills the "New on ShotSpot" feed |
| index | Counts places the live search index doesn't know yet (see below) |

If a source is down, its step is marked ❌ in the job summary and the rest run
on last week's data. Only a failed database load fails the job.

## The search index

The index is built from photos by the model and ships with it (ADR-006). New
places become recognisable through the normal gated model release, never
automatically (ADR-014, ADR-019). The weekly job keeps one GitHub issue,
**"Model release: places waiting for the search index"**, up to date with how
many are waiting, and closes it when there are none.

## Security

No password or key is stored in GitHub.

- The job signs in to Google Cloud **without a key** (Workload Identity
  Federation) as `shotspot-weekly`. That identity only works from this
  repository's `main` branch, and the workflow never runs for pull requests.
- `shotspot-weekly` can read exactly three secrets (Supabase DB URL, TMDB,
  Groq), read and write its own private bucket, and read the live bundle's
  catalogue. Nothing else.
- The keys are fetched at run time and masked in every log line.
- Each API key is only ever sent to its own service (`PoliteClient(auth_host=...)`).

## One-time setup

Run these on your computer, signed in with `gcloud`:

```bash
GCP_PROJECT=shotspot-516120 ./infra/gcp_setup.sh
```

```bash
make gcp-weekly-secrets
```

```bash
gh variable set GCP_WEEKLY_SA --body "shotspot-weekly@shotspot-516120.iam.gserviceaccount.com"
```

```bash
gh variable set GCP_PIPELINE_BUCKET --body "shotspot-516120-shotspot-pipeline"
```

```bash
make weekly-seed
```

The first command is safe to run again; it only adds what's missing. The
second copies the three keys from `.env` into Secret Manager without printing
them. The last uploads this computer's data and caches (about 180 MB; the
model-experiment folders `aliked/` and `film_look/` are skipped) as the job's starting
point, so the first weekly run continues from here instead of starting over.

When a key changes (for example after rotating it), update `.env` and run
`make gcp-weekly-secrets` again.
