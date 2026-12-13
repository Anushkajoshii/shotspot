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

## Grown with street and search photos (13 December), test sets v1.1

`make city` now also runs Mapillary (`data_pipeline.mapillary --city`) and the
Commons and Openverse search (`data_pipeline.mumbai_search --city`), and
`make city-gate` checks both with keypoints. A city re-frozen after it grows
gets a new test set version (`TESTSET=hyderabad-v1.1`); v1 stays as it was.

| | Hyderabad | Chennai |
|---|---|---|
| Street photos fetched / verified | 340 / 7 (3 spots) | 197 / 1 |
| Search finds fetched / verified | 492 / 39 (6 spots) | 364 / 29 (7 spots) |
| Index (photos of spots) | 2,034 of 137 | 1,037 of 86 |
| Test photos (spots) | **39 (19)**, unchanged | **72 (23)**, unchanged |
| Right spot first (95% CI) | 76.9% (64.1–89.7), was 84.6% | 95.8% (90.3–100) |
| Answers that are right | **73.1%** | 100% |
| Known photos answered | 61.5% | **11.1%** |
| Unknown photos turned away | 99.5% | 100% |
| Gate | fail | fail |

- **The free sources don't reach the gate.** Street photos of these cities
  rarely match a Commons photo with 50+ keypoint inliers (8 of 537), so they
  add almost no test photos; search finds only join the index. Test size is
  still the first miss for both cities.
- **Hyderabad got worse, for a reason worth keeping.** Bhagyalakshmi temple
  stands 33 m from Charminar, at its base. Its search finds are photos of
  Charminar, and they pass the keypoint check because the temple's own
  Commons photos show Charminar too. Three Charminar test photos now go to
  the temple. Two spots that close can't be told apart by any photo.
- **Chennai's threshold is still set by 10 val photos**, so it answers 1 in 9.

## Next

The gate does not move. What could still reach it is a change of protocol,
not of data: twin spots (closer than about 50 m) merged or kept out of
search growth, and a threshold fitted on more than one city's val photos.
Each would be measured against Mumbai first, which must not drop.
