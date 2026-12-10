# ADR-024: Mumbai only

**Status:** accepted, 10 December 2026. Takes ADR-022 ("one city in depth")
to its end.

## Context

ADR-022 made Mumbai the city we collect and measure in depth, but the product
still showed nine cities. Anyone who tried a photo from Delhi or Los Angeles
met the thin, 40%-right model of before, and couldn't tell that Mumbai was
the point.

Measuring the live bundle (`dinov2-small-ft-people-20261210-mumbai-all`) on
the 276 Mumbai test photos, each searched with its photographer's photos left
out, showed two things:

- **Other cities didn't hurt Mumbai.** Searching only Mumbai's photos gave the
  same answers (64.1% right first time either way, 0 photos changed).
- **Missing spots did.** 86 of the 276 test photos (31%) were of 15 Mumbai
  spots that weren't in the catalogue at all: Juhu Beach, Nariman Point, Dhobi
  Ghat, Banganga Tank, Bombay High Court, Rajabai Clock Tower and more. In
  total, 34 spots we had collected 2 to 144 verified photos of had never
  reached the app. On the photos of spots that were in it, the live model
  scored 93.2%.

## Decision

ShotSpot knows Mumbai only.

- **Data.**
  - `data_pipeline/config.py` lists Mumbai alone, so every pipeline step and
    the weekly job collect nothing else.
  - The merge adds the Mumbai spot list (the 34 missing spots) and drops other
    cities. The catalogue has 238 places.
  - The catalogue load keeps only titles filmed at a loaded place.
  - Migration 0021 retires everything else in Supabase, as 0014 did for Seoul.
- **Index.** Only catalogue places are indexed: 4,052 photos of 231 places.
  The home page's sample photos are never indexed, so the demo stays a fair
  test.
- **Release gates, rebuilt for Mumbai.**
  - `make release-eval` judges a bundle on the frozen Mumbai test set against
    its own index, leaving out the photographer's photos and near-duplicates.
  - It also uses 361 Commons photos of other cities as the "unknown" photos
    that must get "not a known spot".
  - It fits the calibrator and threshold on the validation half, and writes
    them into the bundle.
  - The CI smoke set is 60 Mumbai test photos (`smoke/v3`), with the same
    leave-out.
- **Website.**
  - The headline says Mumbai, and the four samples are Mumbai photos.
  - Explore opens on Mumbai, and Near me and Add a spot offer Mumbai only.

## Results

On the Mumbai test set v1.2 (276 photos, plus 361 photos of other cities),
release `dinov2-small-ft-people-20261210-mumbai-only`:

| | Before (9 cities) | Mumbai only |
|---|---|---|
| Right first time (Recall@1) | 64.1% | **91.3%** (87.7–94.6) |
| Right in the top 5 | 67.0% | **97.8%** |
| Answers that are right | – | **93.9%** (target 90%) |
| Mumbai photos answered | – | 82% |
| Other cities' photos: "not a known spot" | – | **98.9%** |

The gain comes from the 34 spots now in the catalogue, not from a new model.
The embedding model is unchanged.

The calibration target went from 80% to 90% right answers: with one city
known in depth, a higher bar costs few answers.

## Consequences

- A visitor with a photo from Delhi gets "not a known spot". That is the
  intended answer, and the page says ShotSpot knows Mumbai only.
- The old nine-city test set and its numbers (docs/results.md) are history,
  not the live model.
- Productions, people and saves outside Mumbai are deleted from the live
  database. The pipeline's files still hold them, so adding a city back means
  configuring it and loading again.
