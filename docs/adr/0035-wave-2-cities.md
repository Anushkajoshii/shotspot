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

## Two method fixes (13 December), test sets v1.1

1. **Twin spots.** Spots closer than 50 m (`TWIN_M`) are twins, and a search
   hit filed under a twin is never accepted (`evals.mumbai_eval.verified`).
   Mumbai has 7 twin spots but none of its 30 accepted search hits is at one,
   so nothing changes there. Hyderabad loses 36 of its 39 (Bhagyalakshmi
   temple 30, Lumbini Park 5, Spanish Mosque 1), Chennai 3 of 29.
2. **Mumbai's calibrator.** A city's val half (18 and 10 known photos) is too
   small to set a threshold. `mumbai_release --calibration-from <bundle>`
   uses another bundle's calibrator and threshold unchanged, if it is the
   same model; `make city-gate` borrows the live Mumbai bundle's. Its three
   features (similarity, margin, votes) don't name a city, and the API
   already serves one calibrator for every spot.

| | Hyderabad, twin rule | Hyderabad, + Mumbai's calibrator | Chennai, twin rule | Chennai, + Mumbai's calibrator |
|---|---|---|---|---|
| Test photos (spots) | 39 (19) | 39 (19) | 72 (23) | 72 (23) |
| Right spot first | 84.6% | 84.6% | 95.8% | 95.8% |
| Answers that are right | 86.2% | 80.0% | 100% | **92.9%** |
| Known photos answered | 69.2% | 66.7% | 11.1% | **73.6%** |
| Unknown photos turned away | 99.5% | 99.0% | 100% | 99.3% |
| Misses | size, right answers | size, right answers | size, answered | **size only** |

Mumbai's live bundle, re-run after both changes, scores exactly as before
(R@1 91.3%, right answers 93.9%, answered 81.9%, unknown caught 98.9%).

- **Chennai now misses on size only.** An unseen city, served by Mumbai's
  model and Mumbai's threshold, gives right answers 92.9% of the time.
- **Hyderabad's right answers stay under 90%** with either threshold. Its
  index holds photos the model trained on (from the earlier 9-city dataset),
  so its scores run higher than its accuracy; a threshold set elsewhere
  answers too often.
- **Size is the wall.** Even with every val photo moved to test (no longer
  needed once the calibrator is borrowed), Hyderabad would have 57 and
  Chennai 82, below 100. The free sources are used: Commons in full, street
  photos rarely verify, search hits only join the index.

## Decision on the size bar (13 December)

The gate stays as it is, 100 test photos of 30 spots included. Hyderabad and
Chennai stay in `config.WAVE2`, out of the catalogue and the website, until
they pass it. `make city` and `make city-gate` are ready to re-run when more
photos exist (visitor uploads after launch, ADR-032, or new Commons uploads).
Mumbai is unaffected.
