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

    subgraph Vercel["Vercel"]
        WEB["Web app · Next.js 16<br/>English + हिन्दी · installable PWA<br/>per-request CSP nonce"]
    end

    subgraph GCP["Google Cloud · asia-south1"]
        API["Model API · FastAPI on Cloud Run<br/>2 vCPU · scales to zero<br/>/recognise · /ask · /submit · /feedback"]
        BKT[("Private bucket<br/>model bundles")]
        SM["Secret Manager"]
    end

    subgraph Supabase["Supabase"]
        DB[("Postgres + PostGIS<br/>row-level security<br/>SQL functions")]
        AUTH["Auth<br/>email link · Google"]
    end

    subgraph GH["GitHub"]
        CI["CI on every PR<br/>tests · DB migrations · Docker smoke<br/>smoke eval gate · secret + dependency scans"]
        WK["Weekly job (Mondays)"]
    end

    SRC["Open data<br/>Wikidata · Commons · TMDB<br/>· news articles"]
    GROQ["Groq LLM<br/>extraction · /ask wording<br/>prompt-injection guard"]

    V --> WEB
    WEB -- "photo (deleted after search)" --> API
    WEB -- "public key, read-only" --> DB
    WEB -- sign-in --> AUTH
    API --> DB
    API --> GROQ
    BKT -- "bundle baked into image" --> API
    SM -. keys .-> API
    CI -- "merge to main: build + deploy<br/>(keyless, WIF)" --> API
    WK --> SRC
    WK --> GROQ
    WK -- "new places, productions, feed" --> DB
    SM -. keys .-> WK
```

| Part | Where it runs | What it does |
|---|---|---|
| Web app | Vercel (Next.js, React, Tailwind, MapLibre) | Upload, results, maps, Explore, Near me, camera view, sign-in, Wrapped |
| Model API | Google Cloud Run (Docker, 2 vCPU, scales to zero) | `/recognise`, `/ask`, `/submit`, `/feedback`, `/health` |
| Database | Supabase (Postgres + PostGIS) | Places, productions, people, shots, feed, saves and follows |
| Sign-in | Supabase Auth | Email link or Google; no passwords stored by ShotSpot |
| Model bundles | Private Cloud Storage bucket | Model + index + place catalogue, one folder per version |
| Weekly job | GitHub Actions cron | New productions and spots, article extraction, review queue |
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

Near me, Explore, trails, the bucket list and Wrapped never touch the model.
The browser calls SQL functions in Supabase with the public key, and
row-level security decides what it may read (see [database.md](database.md)).
The camera view and Wrapped read the compass and photo locations on the
device; those never leave the phone ([ADR-010](adr/0010-privacy-by-default.md)).

## Data flow

```mermaid
flowchart LR
    WD["Wikidata<br/>filming locations"] --> PL["data_pipeline"]
    MSM["Movie Scene Map"] --> PL
    CM["Commons photos<br/>+ credits"] --> PL
    TM["TMDB<br/>posters · cast · trailers"] --> PL
    AR["News articles"] --> EX["Groq extraction<br/>Pydantic output<br/>injection guard"] --> RQ["Review queue<br/>(human approves)"] --> PL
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
- **Secrets:** the service-role key, Groq and TMDB keys live only in Google
  Secret Manager. Deploys and the weekly job use keyless Workload Identity
  Federation, limited to `main`, so no cloud key is stored in GitHub.
- **Outbound calls:** each secret header goes only to the host it belongs to.
- **Web:** a strict Content Security Policy with a fresh nonce on every
  request; sign-in redirects go only to pages on ShotSpot.
- **Every PR:** secret scanning (gitleaks, GitGuardian) and dependency audits
  ([SECURITY.md](../SECURITY.md)).
