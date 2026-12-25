# Architecture

ShotSpot has three parts:

1. a **web app** that people use,
2. a **model API** that recognises photos,
3. a **database** of places, productions and people.

A weekly job keeps the database fresh, and every change ships through CI.
Everything runs on free tiers.

## The whole system

```mermaid
flowchart TB
    V(["👤 Visitor<br/>phone or laptop"])

    subgraph Hosts["Cloudflare Workers · Vercel as a second host"]
        WEB["Web app · Next.js 16<br/>installable PWA<br/>per-request CSP nonce"]
    end

    subgraph Render["Render · free plan · Singapore"]
        API["Model API · FastAPI in Docker<br/>0.1 CPU · sleeps when idle<br/>/recognise · /ask · /submit · /feedback · /forget · /hint"]
    end

    subgraph HF["Hugging Face"]
        BKT[("Private store<br/>model bundles · weekly state")]
    end

    subgraph Supabase["Supabase"]
        DB[("Postgres + PostGIS<br/>row-level security<br/>SQL functions")]
        CRON["pg_cron · keep-warm<br/>every 10 min, 08:30–22:30 IST"]
        AUTH["Auth<br/>email link · Google"]
    end

    subgraph GH["GitHub"]
        CI["CI on every PR<br/>tests · DB migrations · Docker smoke<br/>smoke eval gate · secret + dependency scans"]
        WK["Weekly job (Mondays)"]
    end

    SRC["Open data<br/>Wikidata · Commons · TMDB<br/>· Wikipedia articles"]
    GROQ["Groq LLM<br/>extraction · /ask wording<br/>prompt-injection guard"]

    V --> WEB
    WEB -- "photo (deleted after search)" --> API
    WEB -- "public key, read-only" --> DB
    WEB -- sign-in --> AUTH
    API --> DB
    API --> GROQ
    BKT -- "bundle baked into image<br/>(read-only token, build only)" --> API
    CI -- "merge to main, CI green:<br/>deploy this commit" --> API
    WK --> SRC
    WK --> GROQ
    WK -- "new places, productions, feed" --> DB
    BKT <-- "working files" --> WK
    CRON -. "GET /health" .-> API
```

| Part | Where it runs | What it does |
|---|---|---|
| Web app | Cloudflare Workers ([ADR-036](adr/0036-cloudflare-workers-for-the-website.md)), and Vercel as a second host (Next.js, React, Tailwind, MapLibre) | Upload, results, maps, directions, Explore, Near me, camera view, sign-in |
| Model API | Render free plan (Docker, 0.1 CPU, 512 MB, sleeps after 15 idle minutes; [ADR-021](adr/0021-render-free-for-the-api.md)) | `/recognise`, `/ask`, `/submit`, `/feedback`, `/forget`, `/hint`, `/health` |
| Database | Supabase (Postgres + PostGIS) | Places, productions, people, shots, feed, saves and follows |
| Sign-in | Supabase Auth | Email link or Google; no passwords stored by ShotSpot |
| Model bundles | Private Hugging Face dataset repo | Model + index + place catalogue, one folder per version; also the weekly job's working files |
| Weekly job | GitHub Actions cron | New productions and spots, article extraction, review queue |
| Keep-warm | Supabase `pg_cron` + `pg_net` ([migration 0018](../db/migrations/0018_keep_api_warm.sql)) | Calls the API's `/health` every 10 minutes, 08:30 to 22:30 IST, so a visitor rarely waits for Render's free server to wake (25.5 s measured after 15 idle minutes). A new server runs one search before taking traffic. A GitHub Actions schedule did this first, but GitHub ran it only about twice a day |
| Experiments | DagsHub (MLflow + DVC) | Training runs, model registry, versioned data |

## Recognising a photo

```mermaid
flowchart LR
    P["📷 Photo or film frame"] --> G{"GPS?"}
    G -- yes --> N["PostGIS: places<br/>within ~2 km"]
    G -- no --> E
    N --> E["Embed<br/>fine-tuned DINOv2-small<br/>ONNX fp32"]
    E --> S["FAISS HNSW<br/>50 nearest photos<br/>→ ranked places"]
    S --> C["Calibrated confidence<br/>similarity · margin · votes"]
    C -- "≥ threshold" --> A["Spot + map + productions"]
    C -- "below" --> U["Not a known spot"]
```

1. The web app sends the image (and GPS, only if the visitor allows it) to
   `POST /recognise`.
2. **GPS narrows.** With a location, only places within about 2 km are
   searched ([ADR-005](adr/0005-gps-narrows-vision-decides.md)).
3. **Find.** The fine-tuned embedding model turns the image into a vector,
   and FAISS returns the 50 nearest reference photos, grouped by place.
4. **Decide.** Three signals from the search (best similarity, the margin to
   the second place, and how many of the 50 photos agree) become a
   calibrated probability. Below the threshold, the answer is "not a known
   spot" ([ADR-018](adr/0018-calibrated-not-a-known-spot.md)).
5. The image is deleted. One row goes into `upload_log` (model version, top
   answer, confidence, latency), with no image and no GPS.

**Built and measured, but not switched on:** keypoint re-ranking (ALIKED +
LightGlue + RANSAC) didn't beat its cost
([ADR-017](adr/0017-keypoint-reranking-not-shipped-yet.md)), and the int8
model is ready for when traffic grows ([ADR-007](adr/0007-onnx-int8-on-free-cpu.md)).

Near me, Explore, trails and the bucket list never touch the model.
The browser calls SQL functions in Supabase with the public key, and
row-level security decides what it may read.
The camera view reads the compass on the device, and a photo's own
location is read on the phone too; neither is stored ([ADR-010](adr/0010-privacy-by-default.md)).

## Data flow

```mermaid
flowchart LR
    WD["Wikidata<br/>filming locations"] --> PL["data_pipeline"]
    MSM["Movie Scene Map"] --> PL
    CM["Commons photos<br/>+ credits"] --> PL
    TM["TMDB<br/>posters · cast · trailers"] --> PL
    AR["Wikipedia articles"] --> EX["Groq extraction<br/>Pydantic output<br/>injection guard"] --> RQ["Review queue<br/>(human approves)"] --> PL
    PL --> DB[("Supabase")]
    PL --> REF["Reference photos"] --> EMB["Embed"] --> IDX["FAISS index"] --> B["Model bundle<br/>(released by PR)"]
```

Every record carries `added_at`, `source`, `source_url`, `confidence` and
`precision` (city, area or exact spot). New places found by the weekly job
wait in a list until the next model release adds their photos to the index
([ADR-019](adr/0019-weekly-job-reports-index-changes.md)).

## Versioning and releases

The embedding model and its FAISS index ship together as one bundle with one
version tag ([ADR-006](adr/0006-model-and-index-ship-together.md)). The file
`api/BUNDLE_VERSION` names the live bundle; releasing a model is a reviewed
PR that changes it, after `make promote` checks the full test results and
the smoke eval ([ADR-014](adr/0014-separate-code-and-model-releases.md)).
`GET /health` reports what's live.

## Security model

- **Browser:** only the Supabase public key. Row-level security limits it to
  public data and the signed-in person's own saves and follows. A request
  guard (`api_guard()`) refuses anything else at the data API.
- **Secrets:** the API's keys (service role, Groq) live only in Render's
  environment. The weekly job's keys and the deploy hook are GitHub secrets in
  environments only `main` can use. The token Render uses to fetch the model is
  read-only and exists only during the build. No card is on any account.
- **Outbound calls:** each secret header goes only to the host it belongs to.
- **Web:** a strict Content Security Policy with a fresh nonce on every
  request; sign-in redirects go only to pages on ShotSpot.
- **Every PR:** secret scanning (gitleaks, GitGuardian) and dependency audits
  ([SECURITY.md](../SECURITY.md)).
