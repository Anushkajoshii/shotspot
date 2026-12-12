# ADR-035: Wave-2 cities, built and gated one at a time

**Status:** accepted, 13 December 2026. Build plan M23. Extends ADR-024
(Mumbai only) without undoing it: no new city reaches the product until it
passes its own gate.

## Decision

- **One recipe per city.** `make city CITY=<slug>` builds a city's public
  spots (Wikidata landmarks and filming places, the same studio and private
  filters as Mumbai, kept inside the city's box) and its Commons photos in
  `data/processed/<slug>/`. `make city-gate CITY=<slug>` labels and
  keypoint-checks them, freezes the city's test set
  (`evals/testset/<slug>-v1.json`), builds a bundle of that city's photos
  only (`ml/city_bundle.py`) and runs the Mumbai release evaluation on it:
  leave one photographer out, its own calibrator and threshold.
- **The code reads the city from `SHOTSPOT_CITY`** (default `mumbai`), so
  Mumbai's paths, test set and numbers are unchanged. Re-running the live
  bundle gave the same seven gate numbers to the last digit.
- **Wave-2 cities live in `WAVE2`, not `CITIES`.** The weekly job, the
  catalogue and the website see them only after they pass.
- **The city gate**, set on 12 December before either city was measured:
  at least 100 test photos over 30 spots, right spot first at least 80%,
  answers that are right at least 90%, unknown photos turned away at least
  95%. On 13 December one stricter rule was added: at least half the known
  test photos answered (Chennai below shows why).
- **Telugu and Tamil** join the Wikipedia reader (`place_films --city
  --lang te|ta`); finds wait for review like Hindi, Marathi and Gujarati.

## Measured (13 December), live model `dinov2-small-ft-people`

| | Hyderabad | Chennai |
|---|---|---|
| Spots / Commons photos | 138 / 2,185 | 92 / 1,169 |
| Index (photos of spots) | 1,988 of 137 | 1,007 of 86 |
| Test photos (spots) | **39 (19)** | **72 (23)** |
| Right spot first (95% CI) | 84.6% (71.8–94.9) | 95.8% (90.3–100) |
| Answers that are right | **85.2%** | 100% |
| Known photos answered | 64.1% | **5.6%** |
| Unknown photos turned away | 99.5% | 100% |
| Gate | fail | fail |

- **Both fail on size first.** Each photographer counts once per spot, a
  test photo must be keypoint-verified, and Hyderabad loses every photo the
  live model trained on (684 from the earlier 9-city dataset). So 2,185
  photos leave 39 test photos.
- **Chennai answered 4 of 72.** Its val half has 10 known photos, too few to
  set a threshold; "100% right" there means nothing, hence the answered rule.
- **Chennai is unseen by the model and still finds the right spot first
  95.8% of the time**, so the recipe carries; the limit is data, as it was
  for Mumbai (ADR-022).
- **Wikipedia gave one filming spot** (English, Chennai). The Telugu and
  Tamil articles for these places don't mention films at all.

## Next

More verified photos per city, the way Mumbai grew: Mapillary street photos
and the Commons and Openverse search (`mumbai_search`), both still
Mumbai-only. The gate does not move.
