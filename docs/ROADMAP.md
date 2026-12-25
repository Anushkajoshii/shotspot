# Roadmap

ShotSpot was built in milestones. Each milestone ended with working,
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
| 9. One city in depth | Mumbai spot list, dense verified photos, Mumbai test set v1.2 with leave-one-photographer-out (ADR-022) | Done |
| 10. Self-labelling | Opted-in visitor photos join the search once keypoints confirm the spot (ADR-023) | Done |
| 11. Mumbai only | Other cities retired, 34 missing spots added, release gates rebuilt for Mumbai, Mumbai failure gallery (ADR-024) | Done |
| 12. Friends test and final check | Odd photos, questions and links fixed; everyday names in Ask; clean titles, years and cover photos (ADR-037, ADR-038) | Done |

## Now: Mumbai only (10 December 2026)

| Metric | Nine cities (9 Dec, `20261209`) | Mumbai only (10 Dec) |
|---|---|---|
| Test set | v3, place-held-out, 695 images | Mumbai v1.2, leave one photographer out, 637 images |
| Recall@1 | 40.1% (35 to 45) | **91.3%** (87.7 to 94.6) |
| Recall@5 | 56.0% | **97.8%** |
| Right answers when it answers | 80.9% (80% promise) | **93.9%** (90% promise) |
| Unknowns caught | 93.0% | **98.9%** (other cities' photos) |
| Index | 8,616 photos, 924 places | 4,052 photos, 231 places |

The two columns measure different things (unseen places against covered spots), so they aren't a like-for-like gain; on the Mumbai test, the same model went from 64.1% to 91.3% once the 34 missing spots were in the catalogue ([ADR-024](adr/0024-mumbai-only.md)).

## History: the nine-city freeze, 9 December 2026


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

1. **More people trying it**, then fix what two or more of them hit.
2. **More reference photos for thin spots:** about a third of spots have fewer than 5, and accuracy there is about a third ([ADR-022](adr/0022-one-city-in-depth.md)). Free sources are thin, so visitor photos (ADR-023) are the main route.
3. **A real film-frame test set**, from frames we're allowed to use, labelled by hand.
4. **"Why this match?"**: keypoint lines between the photo and its reference. Needs keypoints on the server, which the free CPU can't afford per search yet.
5. **Read the text in photos (OCR)** as one more signal, for station signs and plaques.

## Feature ideas under consideration

These are extras on top of the original plan. Each one is small and makes ShotSpot stand out.

1. **Why this match?** Draw the matching keypoint lines between your photo and the reference photo, so users (and interviewers) can see why the model is sure.
2. **Recreate the shot.** A see-through overlay of the reference photo on the live camera, so you can line up the exact angle from the film.
3. **Golden hour planner.** Uses the sun's position at the spot to suggest when the light will look like the scene.
4. **Spot passport.** Stamps and badges for visiting spots, checked by GPS while you're there and never stored as a history.
5. **Film walk.** Pick a city and a few spots and get a sensible walking order.
6. **Public model card and live stats.** A page showing the current model version, test results, abstain rate and thumbs-up rate from real uploads.
7. **Drift report.** The weekly pipeline compares this week's confidence scores with last month's and flags if the model is getting worse on new kinds of photos.
