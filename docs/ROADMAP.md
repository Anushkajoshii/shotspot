# Roadmap

ShotSpot is built in eight parts. Each part ends with working, tested code.

| Part | What it adds | Status |
|---|---|---|
| 1. Foundation | Repo setup, decision records, database tables, Wikidata / Movie Scene Map / Commons loaders, secret scanning | Done |
| 2. Baseline model | Place-held-out splits, off-the-shelf embeddings, FAISS index, test set v1, evaluation logged to MLflow, DVC | Next |
| 3. Model API | FastAPI `/recognise` and `/health`, Docker, CI, deploy to Google Cloud Run | Done |
| 4. Web app | React PWA: upload page, result card, map | |
| 5. Better model | Kaggle fine-tune, film-look augmentations, keypoint re-ranking, abstain threshold, ONNX int8, CI eval gate | |
| 6. Explore and weekly pipeline | Feed / explore / trail SQL functions, home feed, explore pages, TMDB, Groq extraction, weekly cron, `/ask` | |
| 7. Community | Add-a-spot and review queue, upload log, feedback buttons, failed-query export | |
| 8. On-site fun | Near Me, camera view, play the scene, bucket list, follow, Filmy Travel Wrapped, final docs | |

## Feature ideas under consideration

These are extras on top of the original plan. Each one is small and makes ShotSpot stand out.

1. **Why this match?** Draw the matching keypoint lines between your photo and the reference photo, so users (and interviewers) can see why the model is sure.
2. **Recreate the shot.** A see-through overlay of the reference photo on the live camera, so you can line up the exact angle from the film.
3. **Golden hour planner.** Uses the sun's position at the spot to suggest when the light will look like the scene.
4. **Spot passport.** Stamps and badges for visiting spots, checked by GPS while you're there and never stored as a history.
5. **Film walk.** Pick a city and a few spots and get a sensible walking order.
6. **Public model card and live stats.** A page showing the current model version, test results, abstain rate and thumbs-up rate from real uploads.
7. **Drift report.** The weekly pipeline compares this week's confidence scores with last month's and flags if the model is getting worse on new kinds of photos.
