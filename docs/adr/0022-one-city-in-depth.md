# ADR-022: One city in depth (Mumbai), not nine cities thinly

**Status:** accepted, 9 December 2026

## Context

The friend test on the freeze release (`20261209`) showed three things:

- **Nobody labels anything.** 25 searches, 1 thumbs rating. Data has to come
  in automatically.
- **Thin coverage can't be trained away.** About 8 Commons photos for each of
  924 places in 9 cities gives Recall@1 of about 40%. A photo from a new angle,
  at night or from a film has nothing close to match. Adding 20,000 Google
  Landmarks photos didn't help (results.md, 8 December).
- **Google Lens already wins at "what landmark is this?"** ShotSpot can't
  compete there and shouldn't try.

What Lens doesn't do is the film side: which film scene was shot here, where
exactly the camera stood, and how to take the same shot.

## Decision

Cover **one city in depth**: Mumbai, which has the most films shot at real,
visitable places among our cities (113 films in our database, against 74 for
Delhi; studios such as Film City excluded). Quality over quantity:

1. **Spot list** (`data_pipeline/mumbai.py`): public places a visitor can
   stand in. No studios or sets, homes, hotels or towers.
2. **Film links found automatically.** Film articles from Wikipedia's
   "Films shot in / set in Mumbai" categories are read by `extract.py
   --mumbai`. TMDB stills of those films (`data_pipeline/tmdb_stills.py`) are
   matched to spots by the model and checked, so the model finds films for
   places itself.
3. **Dense reference photos**, collected automatically: many more Commons
   photos per spot, plus street-level imagery.
4. **A real test set**: film stills and photos of covered spots, kept out of
   training, with films split so no film is in both.
5. **Then the model**: a place-recognition backbone, keypoint verification
   (which needs dense references to pay off) and camera position ("stand
   here").

The other 8 cities stay in the database, but the model, the evaluation and
the site focus on Mumbai.

## Consequences

- The headline number becomes "Recall@1 on covered Mumbai spots, including
  film frames", with a coverage map that shows which spots ShotSpot knows.
- TMDB stills are used for evaluation and training only, kept on this
  computer, never shown or committed, and credited.
- Earlier numbers (test set v3, 9 cities) stay in results.md as history.

## How each stage is chosen (added 9 December)

Use the strongest existing model for each stage, and train only where the
Mumbai test set shows that model failing. Finding the spot is a learned
retrieval model. Checking it is learned keypoint matching (ALIKED + LightGlue).
Camera position comes from VGGT-1B-Commercial or COLMAP. None of these is
replaced by a model of our own unless a measured gap calls for it. "Stand
here" for a film shot depends only on the film frame, so it is computed
offline once per frame, not on Render.

## What collecting the data showed (9 December)

- **TMDB backdrops are mostly promo close-ups.** A CLIP zero-shot filter
  (`evals/scene_filter.py`) finds a place in 134 of 5,020. Keypoints plus an
  eye check confirm **2** as a covered spot (Gateway of India in *They Call Him
  OG*, Girgaum Chowpatty in *Satya*). Real film frames therefore can't carry a
  test set yet. Trailers and fan-site screenshots would break those sites'
  terms, so they aren't used.
- **Faces fool keypoint checks.** Before the scene filter, two close-ups of
  faces (a film actor, a judge's portrait under "Bombay High Court") reached
  45 inliers. Real matches reach about 100. Both sides of every match are now
  place photos, and the bar is 50 inliers (`VERIFIED_INLIERS`).
- **GPS and heading don't put the spot in frame.** In a random sample of 24
  Mapillary photos "facing" their spot, the spot was visible in about 5. Only
  keypoint-verified street photos count.
- **Commons categories are noisy too**: museum objects, signs, nearby streets.
  1,072 of 3,738 place photos match a photo of the same spot by another
  photographer (the cleaning used for Google Landmarks v2 "clean"). Eye check:
  about 15 of 16 correct in the weakest verified band.
- **Leak caught:** 157 candidate test photos were in the data today's model
  was trained or chosen on. They are excluded.

## Test set v1 and baseline (9 December)

`evals/mumbai_eval.py`. Commons photos split by photographer and Mapillary by
sequence (40% test, 10% val, 50% train). 15% of spots are held out entirely as
"unknown". The threshold is picked on val. Model: `dinov2-small-ft-people`, the
live model, not retrained. Gallery: 1,234 photos of 138 spots.

| Test queries | Photos | Spots | Recall@1 (95% CI) | Recall@5 |
|---|---|---|---|---|
| Photos (verified) | 367 | 53 | **76.3%** (71.9–80.7) | 90.7% |
| Same photos with a film look | 367 | 53 | **70.8%** (66.2–75.5) | 89.4% |
| Street photos (verified) | 21 | 7 | 61.9% (42.9–81.0) | 100% |

Unknown spots: 34 test photos, 91% caught at the val threshold, AUROC 0.92.
21% of the answers given were wrong.

Real film frames: the Gateway frame is ranked first, by a clear margin (0.78
against 0.56). The *Satya* Chowpatty skyline is missed: Powai Lake,
Bandstand and Marine Drive come within 0.01 of each other. Waterfront skylines
look alike to the model.

Bias to keep in mind: verified queries are photos that share geometry with
another photographer's photo, so they lean easier than a random upload. 2,204
place photos with no match are kept for training but never tested.

What the numbers point to:

1. **Coverage first.** Only 84 of 227 spots have any verified photo. A spot
   with no verified photos can't be tested, and probably can't be answered.
2. **Look-alike waterfronts and skylines** are the clearest model gap.
   Fine-tuning on Mumbai with these as hard negatives is the first training
   run, measured on this test set.
3. **Film look costs 5.5 points** (76.3 → 70.8). That's smaller than the
   coverage gap.
