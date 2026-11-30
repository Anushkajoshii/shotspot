# Architecture

ShotSpot has two halves: a **model API** that recognises photos, and a **database** that holds places, productions and people. A weekly pipeline keeps both fresh.

## Components

| Component | Where it runs | What it does |
|---|---|---|
| Web app | Vercel (React PWA) | Upload, results, maps, explore, camera view |
| Model API | Google Cloud Run (Docker, 2 vCPU, scales to zero) | `/recognise`, `/ask`, `/feedback`, `/health` |
| Database | Supabase (Postgres + PostGIS + pgvector) | Places, productions, people, shots, feed, user saves |
| Weekly pipeline | GitHub Actions cron | Pulls new data, extracts spots, rebuilds the index |
| Experiments | DagsHub (MLflow + DVC) | Training runs, model registry, versioned data |

## Recognising a photo

1. The web app sends the image (and GPS, if the user allows it) to `POST /recognise`.
2. **GPS narrows.** If there is a location, PostGIS returns the places within about 2 km, and only those are searched.
3. **Find.** The ONNX int8 embedding model turns the image into a vector. FAISS returns the 50 nearest reference photos.
4. **Verify.** ALIKED keypoints and LightGlue matching, with RANSAC, count how many points line up geometrically. Candidates are re-ranked by that count.
5. **Decide.** If the calibrated confidence is too low, the answer is "not a known spot".
6. The image is deleted. One row goes into `upload_log` (model version, top answer, confidence, latency), with no image and no GPS.

Near Me, Explore, trails and Wrapped don't touch the model at all. They call SQL functions in Supabase directly from the browser, protected by row-level security (see [database.md](database.md)).

## Data flow

```
Wikidata ─┐
Movie Scene Map ─┤                    ┌─► Supabase (places, productions, shots, feed)
Commons photos ──┼─► data_pipeline ───┤
TMDB · YouTube ──┤                    └─► reference photos ─► embed ─► FAISS index
News articles ───┘ (Groq extraction,                                    │
                    review queue)                                       ▼
                                                      baked into the API Docker image
```

Every record carries `added_at`, `source`, `source_url`, `confidence` and `precision` (city, area or exact spot).

## Versioning

The embedding model and the FAISS index built with it share one version tag ([ADR-006](adr/0006-model-and-index-ship-together.md)). Both are tracked with DVC and baked into the same Docker image, so they can never get out of step. `GET /health` reports the versions that are live.

## Security model

- The browser only has the Supabase **anon** key. Row-level security limits it to public data and the user's own saves.
- The **service-role** key lives only in Google Secret Manager (read by the API) and the pipeline's environment.
- Secrets are scanned on every commit and PR ([SECURITY.md](../SECURITY.md)).
