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
