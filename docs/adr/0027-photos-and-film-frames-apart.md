# ADR-027: Photos and film frames are measured apart

**Status:** accepted, 12 December 2026.

## Context

ShotSpot's promise is "upload a frame, find the spot", but releases were judged
on photos only: one number for both, though a graded, letterboxed night frame
is much harder than a daytime photo. Real film frames can't be downloaded
(ADR-011), and TMDB's stills were removed (ADR-026).

## Decision

Every release reports three kinds of query, each with Recall@1, Recall@5,
share answered and right answers:

1. **Photos**: the frozen test photos, each searched with its photographer
   left out.
2. **Film look**: the same photos with a fixed grade, letterbox and grain
   (`evals/film_look.py`), searched with the same photos left out. Measurable
   at scale, and in CI.
3. **Real film frames**: a private set in `data/private/film_frames/` (git
   ignores it), from the owner's own screenshots or screenshots visitors chose
   to give. Measured only, never trained on, shown or published
   (`evals/film_frames.py`, `make film-frames`).

Gates, each a 3-point drop in Recall@5:

- **CI smoke check:** photos and their film-look copies, against
  `evals/smoke/baseline.json`.
- **`make promote`:** photos (as before), film look and real frames, against
  the production release. Real frames gate once both releases have at least
  20; fewer are reported, not gated, because one frame would move the number
  by 5 points.

## Consequences

- The live model, measured: photos 91.3% / 97.8%, film look 88.4% / 96.0%
  (Recall@1 / Recall@5). On film look it answers 66% of the time instead of
  82%, but stays right 95% of the time it does.
- The film look is a stand-in: a model trained with film-style augmentations
  finds it easier than real frames. The real-frame number is the one to grow.
- Collecting the real frames is the owner's job: a screenshot and one line in
  `labels.csv` each.
