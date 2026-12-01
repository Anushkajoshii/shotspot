<div align="center">

# 🎬 ShotSpot

**Upload a photo, reel screenshot or film frame. ShotSpot finds the exact real-world spot, and every film, series, music video and YouTube video shot there.**

[![CI](https://github.com/Anushkajoshii/shotspot/actions/workflows/ci.yml/badge.svg)](https://github.com/Anushkajoshii/shotspot/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-261230.svg)](https://github.com/astral-sh/ruff)
![Status](https://img.shields.io/badge/status-live-brightgreen)
[![Live](https://img.shields.io/badge/try%20it-live-brightgreen)](https://shotspot-by-aj.vercel.app)

**▶ Try it live: [shotspot-by-aj.vercel.app](https://shotspot-by-aj.vercel.app)** (English and हिन्दी)

[How it works](#how-it-works) · [Features](#features) · [Results](#evaluation) · [Failure gallery](docs/failures.md) · [Architecture](docs/architecture.md) · [Run it](#run-it-locally)

<img src="docs/images/demo.gif" width="320" alt="ShotSpot on a phone: a photo of City Palace, Jaipur is recognised, then its place page, map, the film The Fall, Near me and the Hindi home page">

<sub>The live site on a phone. Photos: Antoine Taveneaux (uploaded, CC BY-SA 3.0) and Rakesh Krishna Kumar (reference, CC BY-SA 2.0), via Wikimedia Commons; poster from TMDB.</sub>

</div>

---

## The idea

You see a stunning street in a Bollywood song, a K-drama café or a Hollywood chase scene and wonder: *where is that, and can I go there?*

Existing filming-location sites make you search by film name. ShotSpot works the other way round: **show it a picture and it tells you the place**. That means:

- recognising a place from a **colour-graded, letterboxed, dramatically lit film frame**, not just a tourist photo;
- answering at **spot level** ("Gateway of India, south arch"), not city level ("Mumbai");
- and honestly saying **"not a known spot"** instead of guessing.

The recognition model is the hero. Everything around it (maps, star trails, a camera view that labels what was filmed around you) makes it fun to use.

**Coverage:** India first (**Mumbai, Jaipur, Goa**), plus **Los Angeles** and **Seoul**.

## What makes it different

| What most projects do | What ShotSpot does |
|---|---|
| A map you search by film name | Recognise the place **from a photo**, using a fine-tuned model |
| Off-the-shelf image search | **Film-look augmentations**, **keypoint re-ranking** and a **calibrated "not a known spot"**, each measured in an ablation table |
| A fixed dataset | A **weekly pipeline** adds new productions and spots, and retrains on failed uploads |
| Mostly Hollywood | **India first** |

## How it works

```mermaid
flowchart LR
    U[📷 Photo or film frame] --> API

    subgraph API["Model API · FastAPI on Google Cloud Run"]
        direction LR
        E[Embed<br/>fine-tuned DINOv2<br/>ONNX] --> S[Search<br/>FAISS HNSW<br/>50 nearest photos]
        S --> D{Calibrated<br/>confidence}
    end

    G[📍 Optional GPS] -. narrows to 2 km .-> S
    D -- high enough --> M[Spot + map + productions]
    D -- too low --> N["Not a known spot"]

    subgraph Weekly["Weekly pipeline · GitHub Actions"]
        W[Wikidata · TMDB · Commons<br/>· news articles via LLM] --> DB[(Supabase<br/>Postgres + PostGIS)]
    end

    DB --> M
```

1. **Find.** A fine-tuned embedding model turns the photo into a vector. FAISS returns the 50 closest reference photos in milliseconds.
2. **Decide.** Three signals from the search (how similar the best photo is, how far ahead the best place is, and how many of the 50 photos agree) become a calibrated probability. Below the threshold, the answer is "not a known spot". ShotSpot never guesses where an unknown photo was taken.
3. **Measured, not shipped.** Keypoint re-ranking (ALIKED + LightGlue + RANSAC) and an int8 model were built and tested; neither earned its place yet ([ADR-017](docs/adr/0017-keypoint-reranking-not-shipped-yet.md), [ADR-007](docs/adr/0007-onnx-int8-on-free-cpu.md)).

The full system (web app, sign-in, secrets, CI and the weekly job) is drawn in [docs/architecture.md](docs/architecture.md).

Every major design choice is written up as a short [Architecture Decision Record](docs/adr/).

## Features

| Feature | |
|---|---|
| **Recognise a photo**: spot, map and productions, or "not a known spot" (English + Hindi) | ✅ Live |
| **New on ShotSpot**: home feed of everything added in the last 14 days | ✅ Live |
| **Explore** a city, a production or a star's filming trail | ✅ Live |
| **Ask in plain English**, answered only from the database | ✅ Live |
| **Add a spot**, with a review queue | ✅ Live |
| **Near me** list and map, and a **camera view** that points to spots around you | ✅ Live |
| **Sign in** (email link), **bucket list**, follows and **Play the scene** trailers | ✅ Live |
| **Filmy Travel Wrapped**: a share card from your holiday photos, read on your phone only | ✅ Live |

## Tech stack

| Layer | Tools |
|---|---|
| **Model** | PyTorch, DINOv2 / SigLIP fine-tuned with metric learning (`pytorch-metric-learning`) |
| **Retrieval and verification** | FAISS (HNSW), ALIKED + LightGlue, OpenCV RANSAC |
| **Serving** | ONNX Runtime, FastAPI, Docker (non-root, hash-pinned dependencies), Google Cloud Run with keyless deploys |
| **MLOps** | MLflow + DVC on DagsHub, GitHub Actions (CI, eval gate, weekly pipeline) |
| **Data** | Wikidata SPARQL, Wikimedia Commons, Movie Scene Map (CC0), TMDB, YouTube Data API |
| **Database and sign-in** | Supabase: Postgres, PostGIS, row-level security, Auth (email link; Google ready to switch on) |
| **LLM helper** | Groq (gpt-oss) with Pydantic structured output and a prompt-injection guard |
| **Web app** | Next.js 16, React, Tailwind, MapLibre GL (OpenStreetMap tiles), English + Hindi, installable PWA on Vercel |
| **Quality** | uv, ruff, pytest, pre-commit, gitleaks secret scanning |

## Evaluation

| At a glance (live model) | |
|---|---|
| Recall@5 on places it never saw in training | **49.9%** (off-the-shelf: 43.9%) |
| Answers that are right when it does answer | **80.2%** |
| Unknown places that get "not a known spot" | **94.5%** |
| Speed on 2 free CPUs | **81 ms** p50, 88 ms p95 |
| Web app (Lighthouse, phone) | 85 to 100 performance, 100 accessibility |

Every number, with its source file: [docs/results.md](docs/results.md). Where and why it goes wrong, with real photos: [docs/failures.md](docs/failures.md).

Results are measured on a **place-held-out** test set: no place in the test set has any photos in training, so the scores reflect places the model has truly never seen.

- **Test set:** about 600 images across the five cities. Half are film and music-video frames, half are site photos held out of training. A further 100 "unknown" photos check that the model says "not a known spot".
- **Metrics:** Recall@1, Recall@5, mAP@5, median distance error (km), abstain precision, wrong-but-confident rate, and p50 / p95 latency on a free CPU.
- **CI gate:** a 60-image smoke eval runs on every pull request and fails the build if Recall@5 drops by more than 3 points.

### Ablation

**Test set v2:** 431 photos of 125 held-out places, plus 201 photos of places not in the database (632 images). Brackets show 95% confidence intervals. Full report: [evals/results/ablation.md](evals/results/ablation.md), generated by `evals/ablations.py` from the saved results.

| Step | Recall@1 · site | Recall@5 · site | Recall@1 · film look | Recall@5 · film look |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 32.0% (28 to 36) | 43.9% (39 to 48) | 28.1% (24 to 32) | 40.1% (35 to 45) |
| + fine-tuned (Multi-Similarity) | 33.9% (29 to 39) | 47.8% (43 to 53) | 27.8% (23 to 32) | 43.4% (39 to 48) |
| + film-look augmentations | 35.5% (31 to 40) | 49.9% (45 to 55) | 28.5% (24 to 33) | 44.5% (40 to 49) |
| + keypoint re-ranking (not shipped, see ADR-017) | 36.4% (32 to 41) | 49.9% (45 to 55) | 30.4% (26 to 35) | 44.5% (40 to 49) |
| + int8 quantised (ready, not shipped, see ADR-007) | 34.1% (30 to 39) | 49.2% (45 to 54) | 27.8% (24 to 32) | 42.9% (38 to 48) |

**Saying "not a known spot" (calibrated so answers are right at least 80% of the time):**

| Step | Right answers (test) | Known photos answered correctly | Unknown caught | Calibration error |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 82.3% | 18.3% | 95.5% | 0.034 |
| + fine-tuned (Multi-Similarity) | 74.8% | 20.0% | 92.5% | 0.038 |
| + film-look augmentations | 80.2% | 21.6% | 94.5% | 0.046 |

**What the numbers say:**
- **Calibration (milestone 18) made answers trustworthy.** Before, 57.5% of answers were wrong. Now three search signals become a probability, calibrated on val, and ShotSpot answers only when it should be right at least 80% of the time. On test, 80.2% of answers are right, 94.5% of unknown places get "not a known spot", and the calibration error is just 0.046. The trade-off is that it answers about a quarter of known-place photos (see [ADR-018](docs/adr/0018-calibrated-not-a-known-spot.md)).
- **Recall improves modestly.** Recall@5 on site photos rose 6 points (44% → 50%), and its confidence intervals barely overlap. The Recall@1 gain (+3.5) is within the intervals, so it's not certain yet.
- **Before calibration, fine-tuning had already made "not a known spot" safer.** With one threshold on raw similarity, it caught 70% of unknown places (up from 43%) and confident wrong answers fell from 71% to 58%.
- **A correction.** On the smaller v1 test set (123 photos), film-look Recall@1 seemed to rise from 31.7% to 39.0%. On v2 (431 photos) it's flat (28% → 28.5%), so that gain was mostly chance. The film-frame gap is still open; real film frames and keypoint re-ranking are next.
- **By city:** Jaipur 83% and Mumbai 56% Recall@1 are strong; Goa (10%, only 10 test photos) and Seoul (28%) are the weakest.
- **Keypoint re-ranking (ALIKED + LightGlue + MAGSAC) was built and measured, but isn't switched on.** On the same search it fixed 15 answers and broke 11 (+0.9 points, within the margin), made "not a known spot" weaker, and costs +0.46 s per photo. Commons photos of one place are often taken from very different angles, so few points line up. See [ADR-017](docs/adr/0017-keypoint-reranking-not-shipped-yet.md).
- **int8 quantization was built and measured.** It's 1.8× faster (45 ms against 81 ms per photo on 2 CPUs), uses half the memory, and the model is 3.5× smaller, but it consistently costs about one point of accuracy. Both are already fast, so fp32 stays live and int8 is ready for when traffic grows ([ADR-007](docs/adr/0007-onnx-int8-on-free-cpu.md)).
- **In production, every photo is indexed** (6,874 photos of 831 places), not just the evaluation's reference set. Held-out photos only exist to measure the model honestly.

Film frames and site photos are reported separately, because the gap between them is the problem this project sets out to close.

## Privacy and responsible use

- Uploaded photos are **deleted right after the search**. No image or GPS is ever logged.
- ShotSpot only recognises **known public filming locations**. It will not locate homes, cafés or people.
- Star trails show only filming locations and public events **at least 30 days old**, enforced in the database.
- No film stills or downloaded videos: clips play through the official YouTube embed, photos come from Wikimedia Commons with credit.

See [ADR-010](docs/adr/0010-privacy-by-default.md), [ADR-011](docs/adr/0011-link-dont-copy.md) and [SECURITY.md](SECURITY.md).

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and Python 3.11. Docker is optional.

```bash
git clone https://github.com/Anushkajoshii/shotspot.git
cd shotspot
make setup            # install packages and git hooks
cp .env.example .env  # add your own keys (see docs/setup.md)
make test             # run the test suite
make wikidata         # pull filming locations for all five cities
make commons          # download reference photos with their credits
```

**Run the app locally:** start the API with `make dev`, then the website with `make web` (see [web/README.md](web/README.md)).

**Run the model API** (after `make baseline`, `make export-onnx` and `make bundle`):

```bash
make dev              # http://localhost:7860/docs
make api-run          # the production Docker image, limited to 2 CPUs like the free server
```

The endpoints are described in [docs/api.md](docs/api.md), and releases in [docs/deployment.md](docs/deployment.md).

To create the database, make a free Supabase project, put its connection string in `.env` as `SUPABASE_DB_URL`, and run `make db-migrate`. Run `make help` for every command. The free accounts you need are listed in [docs/setup.md](docs/setup.md).

Before a release, friends test it on real phones with the kit in [docs/testing-with-friends.md](docs/testing-with-friends.md) (English and Hindi), which also records the Lighthouse scores.

## Project structure

```
shotspot/
├── data_pipeline/   # Wikidata, Movie Scene Map, Commons, TMDB, YouTube loaders
├── ml/              # training, embeddings, FAISS index, re-ranking, calibration
├── api/             # FastAPI model service
├── db/migrations/   # Supabase tables, PostGIS, row-level security
├── evals/           # test-set labels and evaluation scripts
├── web/             # Next.js web app (English + Hindi)
├── tests/           # pytest suite
└── docs/            # architecture, setup guide, ADRs, roadmap
```

## Engineering practices

- **Decisions are written down:** 19 [ADRs](docs/adr/) explain the "why" behind the design, including two features that were built, measured and *not* shipped.
- **Small, conventional commits** (`feat:`, `data:`, `eval:`, `ci:`) on feature branches, merged through pull requests with CI.
- **Tested:** 219 Python tests and 100 web tests; every database migration is applied to PostGIS in CI, with row-level security and privacy checks.
- **Secure by default:** every commit and PR is scanned for secrets, and no keys live in the repo. The API validates uploads, rate-limits clients without storing IPs, and runs as a non-root user.
- **Production-like CI:** every PR builds the real Docker image and calls its endpoints. Merges to `main` deploy automatically.
- **Quality gates:** every PR runs a 60-photo smoke eval through the API's own code, and CI blocks it if Recall@5 drops more than 3 points. Promoting a model needs its full test-set results and registers it in the MLflow model registry.
- **Polite to open data:** the pipeline identifies itself, rate-limits itself and caches every response.

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Foundation, baseline model, API, web app, fine-tuning, film-look augmentations, calibration, int8, eval gate | ✅ Done |
| 2 | Home feed, Explore, TMDB, LLM extraction, weekly pipeline, Ask, add-a-spot, feedback loop | ✅ Done |
| 3 | Near me, camera view, sign-in, bucket list, Wrapped, phone audit, final docs | ✅ Done |
| Next | Friend testing, cleaner reference photos, reading text in photos (OCR), more Indian filming spots | 🔜 |

Full details in [docs/ROADMAP.md](docs/ROADMAP.md) and the [issues](https://github.com/Anushkajoshii/shotspot/issues).

## Known limitations

- **It answers about a quarter of known-place photos.** It's tuned to be right 80% of the time when it answers, so the rest get "not a known spot". Honest, but not always helpful.
- **Lookalike places fool it.** Seoul metro stations share one design, and 11 of its 23 wrong answers on test were one station mistaken for another. It can't read signs yet ([failure gallery](docs/failures.md)).
- **Film frames are harder than photos.** Recall@5 drops from 49.9% to 44.5% with a simulated film look, and the test set has no real film frames yet, because they can't be shared openly.
- **India coverage is thin where it matters most.** Open data links few Indian spots to films: Mumbai has 118 places but only 54 filming links, and none in south Mumbai (the Gateway of India has none). The weekly pipeline, article extraction and add-a-spot exist to grow this.
- **Some reference photos aren't of the place** (plaques, scanned archive sheets). Filtering them out is the next data fix.
- **Studio sets, CGI and tight close-ups** can't be matched to a real place.
- **Free tiers:** the API scales to zero, so the first search after a quiet spell takes a few seconds longer; sign-in emails use Supabase's built-in sender, which only sends a few an hour.
- **Live numbers are still mostly the author's own testing** (about 30 searches); friend testing comes next.

## Credits and licence

Code is released under the [MIT licence](LICENSE). Data keeps its own licences, listed in [DATA_CREDITS.md](DATA_CREDITS.md).

This product uses the TMDB API but is not endorsed or certified by TMDB.

## Author

**Anushka Joshi** · [GitHub](https://github.com/Anushkajoshii)
