<div align="center">

# 🎬 ShotSpot

**Upload a photo, reel screenshot or film frame. ShotSpot finds the real-world spot, and the films, series and videos we know were shot there.**

[![CI](https://github.com/Anushkajoshii/shotspot/actions/workflows/ci.yml/badge.svg)](https://github.com/Anushkajoshii/shotspot/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-261230.svg)](https://github.com/astral-sh/ruff)
![Status](https://img.shields.io/badge/status-live-brightgreen)
[![Live](https://img.shields.io/badge/try%20it-live-brightgreen)](https://shotspot-by-aj.vercel.app)

**▶ Try it live: [shotspot-by-aj.vercel.app](https://shotspot-by-aj.vercel.app)**

[How it works](#how-it-works) · [Features](#features) · [Results](#evaluation) · [Failure gallery](docs/failures.md) · [Architecture](docs/architecture.md)

<img src="docs/images/demo.gif" width="320" alt="ShotSpot on a phone: a selfie in front of the Gateway of India is recognised, with the films shot there, then Ask answers what was filmed in Hyderabad">

<sub>The live site on a phone. Photos: Antoine Taveneaux (uploaded, CC BY-SA 3.0) and Rakesh Krishna Kumar (reference, CC BY-SA 2.0), via Wikimedia Commons; poster from TMDB.</sub>

</div>

---

## The idea

You see a street in a Bollywood song or a Hollywood chase scene and wonder: *where is that, and can I go there?* Filming-location sites make you search by film name. ShotSpot works the other way round: **show it a picture and it tells you the place**, even from a colour-graded, letterboxed film frame, and it says **"not a known spot"** instead of guessing.

**Coverage:** built for India (Mumbai, Delhi, Hyderabad, Jaipur, Agra, Udaipur, Jodhpur, Goa), but most filming data so far is from Los Angeles: open data names far more Hollywood filming spots. The weekly job keeps adding Indian ones.

## How it works

```mermaid
flowchart LR
    U[👤 Visitor] --> WEB[Web app<br/>Next.js on Vercel]
    WEB -- photo --> API
    WEB -- question --> ASK

    subgraph API["Model API · FastAPI on Render (free)"]
        direction LR
        E[Embed<br/>fine-tuned DINOv2<br/>ONNX] --> S[Search<br/>FAISS HNSW<br/>50 nearest photos]
        S --> D{Calibrated<br/>confidence}
        ASK["/ask"]
    end

    G[📍 Optional GPS] -. narrows to 2 km .-> S
    D -- high enough --> M[Spot + map + productions]
    D -- too low --> N["Not a known spot"]
    ASK --> GROQ[Groq gpt-oss-20b<br/>question → database lookup]

    subgraph Weekly["Weekly pipeline · GitHub Actions"]
        W[Wikidata · TMDB · Commons<br/>· Wikipedia articles via LLM] --> DB[(Supabase<br/>Postgres + PostGIS)]
    end

    GROQ --> DB
    DB --> M
```

<sub>Full diagram with sign-in, secrets, releases and the keep-warm schedule: [docs/architecture.md](docs/architecture.md).</sub>


1. **Find.** A fine-tuned DINOv2 model turns the photo into a vector; FAISS returns the 50 closest reference photos in milliseconds.
2. **Decide.** How similar the best photo is, how far ahead the best place is, and how many photos agree become a calibrated probability. Below the threshold the answer is "not a known spot".
3. **Measured, not shipped.** Keypoint re-ranking and an int8 model were built and tested; neither earned its place yet ([ADR-017](docs/adr/0017-keypoint-reranking-not-shipped-yet.md), [ADR-007](docs/adr/0007-onnx-int8-on-free-cpu.md)).

Every major choice has an [Architecture Decision Record](docs/adr/) (23 of them).

## Features

| Feature | |
|---|---|
| **Recognise a photo** (yours, or one of four held-out samples): spot, map, directions and productions, or "not a known spot" | ✅ Live |
| **New on ShotSpot**: home feed of everything added in the last 14 days | ✅ Live |
| **Explore** a city, a production or a star's filming trail | ✅ Live |
| **Ask in plain English**, answered only from the database | ✅ Live |
| **Add a spot**, with a review queue | ✅ Live |
| **Near me** list and map, and a **camera view** that points to spots around you | ✅ Live |
| **Sign in** (email link), **bucket list**, follows and **Play the scene** trailers | ✅ Live |

## At a glance

| Live model, place-held-out test set | |
|---|---|
| Recall@1 / Recall@5 on places it never saw in training | **40.1%** / **56.0%** |
| Answers that are right when it does answer | **80.9%** |
| Unknown places that get "not a known spot" | **93.0%** |
| Speed on 2 free CPUs | **81 ms** p50, 88 ms p95 |
| Index | 8,616 photos of 924 places |

The test set (695 images: 439 photos of 133 held-out places, 256 of places not in the database) shares no place with training. A 60-photo smoke eval runs on every pull request and blocks it if Recall@5 drops more than 3 points. Every number with its source, the earlier releases and the full ablation tables: [docs/results.md](docs/results.md). Where it goes wrong, with real photos: [docs/failures.md](docs/failures.md).

**Stack:** PyTorch and `pytorch-metric-learning`, FAISS, ONNX Runtime, FastAPI on Render (free plan, no card), Supabase (Postgres, PostGIS, row-level security), Next.js on Vercel, MLflow + DVC, GitHub Actions.

**Tested:** 256 Python tests and 108 web tests (`pytest --collect-only -q`, `npm test`); every database migration is applied to PostGIS in CI, and every PR is scanned for secrets and vulnerable dependencies.

## Privacy and responsible use

- Uploaded photos are **deleted right after the search**. No GPS or IP is ever logged.
- A photo is kept for training **only if you tick the box** for it: a small copy without EXIF or GPS, in private storage, deletable from the result and gone after 6 months anyway ([ADR-020](docs/adr/0020-opt-in-photos-for-training.md)).
- A kept photo joins the photo search **only if keypoints confirm the spot** it shows, never on the model's word alone. In a simulation on held-out test photos, this cut wrong labels from 1 in 3 to 0 when visitors gave a thumbs up ([ADR-023](docs/adr/0023-self-labelling-loop.md)).
- ShotSpot only recognises **known public filming locations**. It will not locate homes, cafés or people.
- Star trails show only filming locations and public events **at least 30 days old**, enforced in the database.
- No film stills or downloaded videos: clips play through the official YouTube embed, photos come from Wikimedia Commons with credit.

See [ADR-010](docs/adr/0010-privacy-by-default.md), [ADR-011](docs/adr/0011-link-dont-copy.md) and [SECURITY.md](SECURITY.md).

## Known limitations

- **It answers about a quarter of known-place photos.** It's tuned to be right 80% of the time when it answers, so the rest get "not a known spot".
- **Lookalikes and neighbours fool it**, and it can't read signs yet ([failure gallery](docs/failures.md)).
- **Film frames are harder than photos:** Recall@1 drops from 40% to 24% on a cinema-style screenshot.
- **India coverage is thin.** Open data rarely names the exact spot an Indian film was shot at; Los Angeles has far more.
- **Studio sets, CGI and tight close-ups** can't be matched to a real place.
- **Free tiers:** the first search after a quiet spell takes a few seconds longer.
- **Live numbers** are still mostly the author's own testing; friend testing comes next.

## Run it locally

```bash
cp .env.example .env       # fill in only what you need; nothing is required to run the tests
make setup                 # Python dependencies (uv) and git hooks
make test                  # Python tests
cd web && npm ci && npm test
make dev                   # the model API on :7860 (needs a model bundle in bundles/)
make web                   # the web app on :3000
```

## Credits and licence

MIT © 2026 Anushka Joshi. See [LICENSE](LICENSE). Data keeps its own licences, listed in [DATA_CREDITS.md](DATA_CREDITS.md).

This product uses the TMDB API but is not endorsed or certified by TMDB.

## Author

**Anushka Joshi** · [GitHub](https://github.com/Anushkajoshii)
