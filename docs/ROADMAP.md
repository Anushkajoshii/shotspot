# Roadmap

ShotSpot was built in three phases. Each milestone ended with working,
tested code, merged through a pull request with CI.

| Part | What it adds | Status |
|---|---|---|
| 1. Foundation | Repo setup, decision records, database tables, Wikidata / Movie Scene Map / Commons loaders, secret scanning | Done |
| 2. Baseline model | Place-held-out splits, off-the-shelf embeddings, FAISS index, test set, evaluation logged to MLflow, DVC | Done |
| 3. Model API | FastAPI `/recognise` and `/health`, Docker, CI, deploy (Cloud Run, then Render's free plan: ADR-021) | Done |
| 4. Web app | Next.js PWA: upload page, result card, map | Done |
| 5. Better model | Fine-tune, film-look augmentations, keypoint re-ranking (measured, not shipped), calibrated "not a known spot", ONNX int8 (ready, not shipped), CI eval gate | Done |
| 6. Explore and weekly pipeline | Feed / explore / trail SQL functions, home feed, explore pages, TMDB, Groq extraction, weekly cron, `/ask` | Done |
| 7. Community | Add-a-spot and review queue, upload log, feedback buttons, failed-query export | Done |
| 8. On-site fun | Near me, camera view, Play the scene, bucket list, follow, phone audit, final docs | Done |

## Freeze: 9 December 2026

Model work (more training data, retraining) continues until **9 December
2026**. After that date only bug fixes go in, and the numbers below are
final.

| Metric | 2 Dec (`20261202b`) | Final (9 Dec, `20261209`) |
|---|---|---|
| Recall@1, site photos, place-held-out | 40.1% | **40.1%** (35 to 45) |
| Recall@5, site photos | 56.0% | **56.0%** |
| Right answers when it answers | 80.9% | **80.9%** |
| Unknown places caught | 93.0% | **93.0%** |
| Model time per photo, p50 / p95 | 81 / 88 ms (2 CPUs) | 1.14 / 1.37 s (Render free, 0.1 CPU) |
| Live search end to end, p50 / p95 (author's laptop) | not measured | 1.7 / 2.3 s (25.5 s after the server sleeps) |
| Index size | 8,616 photos, 924 places | **8,616 photos, 924 places** |
| Places that list their films | 250 | **283** |
| Friend-test thumbs-up rate | not measured yet | after the friend test |
| Friend-test "not a known spot" rate | not measured yet | after the friend test |

The model is the same as on 2 December. Training with Google Landmarks v2 and an int8 model were measured before the freeze and neither beat it ([results.md](results.md)). The 9 December release only adds films found in Wikipedia articles to the place lists. Latency moved because the API left Google Cloud for Render's free plan ([ADR-021](adr/0021-render-free-for-the-api.md)).

Test set v3 at freeze: 695 images (439 photos of 133 held-out places, 256 of
places not in the database). Sources: [results.md](results.md).

## Next

1. **Friend testing**, then fix what two or more people hit.
2. **Cleaner reference photos:** leave out plaques, documents, scanned archive sheets and vehicle close-ups ([failures.md](failures.md), §2).
3. **Read the text in photos (OCR)** as one more signal, for station signs and plaques.
4. **"One of these"** when the top places are lookalikes close together.
5. **More Indian filming spots** through article extraction and add-a-spot.

## Feature ideas under consideration

These are extras on top of the original plan. Each one is small and makes ShotSpot stand out.

1. **Why this match?** Draw the matching keypoint lines between your photo and the reference photo, so users (and interviewers) can see why the model is sure.
2. **Recreate the shot.** A see-through overlay of the reference photo on the live camera, so you can line up the exact angle from the film.
3. **Golden hour planner.** Uses the sun's position at the spot to suggest when the light will look like the scene.
4. **Spot passport.** Stamps and badges for visiting spots, checked by GPS while you're there and never stored as a history.
5. **Film walk.** Pick a city and a few spots and get a sensible walking order.
6. **Public model card and live stats.** A page showing the current model version, test results, abstain rate and thumbs-up rate from real uploads.
7. **Drift report.** The weekly pipeline compares this week's confidence scores with last month's and flags if the model is getting worse on new kinds of photos.
