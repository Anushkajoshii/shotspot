# Results

Every number on this page comes from a file in this repository, and the
script that made it is named next to it.

## Live model: Mumbai only (10 December 2026)

Release `dinov2-small-ft-people-20261210-mumbai-only` ([ADR-024](adr/0024-mumbai-only.md)): the same embedding model, with an index of Mumbai's 238 catalogue places (4,052 photos of 231 places). It is scored on the frozen Mumbai test set v1.3 (v1.2 without one TMDB still the release never read; [ADR-026](adr/0026-licences-a-business-may-reuse.md)): 276 photos, each searched with its photographer's photos and near-duplicates left out of the index, plus 361 Commons photos of other cities that should get "not a known spot". The calibrator is fitted on the validation half. Source: `evals/results/release-dinov2-small-ft-people-20261210-mumbai-only.json` (`make release-eval`).

| | Before (9-city index) | Mumbai only |
|---|---|---|
| Recall@1 | 64.1% | **91.3%** (87.7–94.6) |
| Recall@5 | 67.0% | **97.8%** (96.0–99.3) |
| Right answers (target 90%) | – | **93.9%** |
| Mumbai photos answered | – | 81.9% |
| Other cities' photos: "not a known spot" | – | **98.9%** |
| AUROC, Mumbai vs other cities | – | 0.982 |

Before, 86 of the 276 test photos showed 15 spots missing from the catalogue (34 such spots in all). Adding them, not dropping other cities, is what moved Recall@1. Searching only Mumbai's photos changed no answers.

### Photos and film frames, apart (build plan M14)

A film frame is harder than a photo: colour grade, black bars, night. Every release now reports three kinds of query separately, and `make promote` and the CI smoke check block a drop of more than 3 points of Recall@5 in any of them ([ADR-027](adr/0027-photos-and-film-frames-apart.md)).

| Same 276 test photos, same leave-out | Recall@1 | Recall@5 | Answered | Right when it answers |
|---|---|---|---|---|
| Photos | **91.3%** | 97.8% | 81.9% | 95.6% |
| Film look (fixed grade, letterbox, grain; [film_look.py](../evals/film_look.py)) | **88.4%** | 96.0% | 65.9% | 95.1% |
| Real film frames (private set) | not measured yet: 0 frames | | | |

"Right when it answers" here counts Mumbai photos only; the 93.9% above also counts other cities' photos it wrongly answered. The film look costs 3 points of Recall@1 and makes the model hold back far more often (66% answered against 82%), but what it does say stays right. Real frames come only from the owner's own screenshots or ones visitors chose to give, kept on one computer and never committed or shown (`make film-frames`); they're reported, and gate releases once there are 20.

The CI smoke set is 60 Mumbai test photos: Recall@1 91.7%, Recall@5 96.7%, answers right 97.4%; their film-look copies: Recall@1 81.7%, Recall@5 96.7%.

The sections below describe the earlier nine-city model and test set.

### Tried on 12 December, not shipped: close-call keypoints and multi-crop (M16)

Chosen on a 600-photo dev set, then measured once on the Mumbai test set (ADR-034).

| Change | Test Recall@1 | Shipped? |
|---|---|---|
| Live | 91.3% | |
| Keypoint second opinion on close calls (ALIKED + LightGlue) | **93.5%** (6 fixed, 0 broken) | No: needs torch, too big for the free server |
| Same with SIFT (fits the free server) | 91.3% | No: doesn't help |
| Centre + mirror query (dev's pick within the speed budget) | 92.0% | No: within noise, doubles embedding time |
| Left, centre and right crops | 93.5% | No: gains on test only, not on dev |
| int8 query against the full-precision index | 91.3%, 2.2× faster embedding | Ready |
| Mumbai fine-tune (A) | 92.0%, but right answers 92.4% (from 93.9%) and unknowns caught 97.2% (from 98.9%) | No: lowers two gates |
| Same plus 580 extra Mumbai photos (B) | 92.0%, right answers 91.7%, unknowns caught 97.0% | No: lowers three gates |

## Recognising a place

**Live model:** `dinov2-small-ft-people-20261202b-all` (8,616 photos of 924
places in the live index).

**Test set v3** is place-held-out: 439 photos of 133 places the model never
saw in training or tuning, plus 256 photos of places that aren't in the
database at all (695 images, nine cities). Brackets show 95% confidence
intervals.

| | Site photos | Simulated film look |
|---|---|---|
| Recall@1 | **40.1%** (35 to 45) | 33.9% (29 to 38) |
| Recall@5 | **56.0%** (51 to 61) | 50.1% (45 to 55) |
| Median distance error | 3.8 km | 8.5 km |

**"Not a known spot"**, calibrated on val so answers are right at least 80%
of the time, checked on test:

| | Live model |
|---|---|
| Answers that are right | **80.9%** |
| Unknown places that get "not a known spot" | **93.0%** |
| Known-place photos answered (and right) | 26.9% |
| Calibration error (lower is better) | 0.043 |

It answers about a quarter of known-place photos. The rest get an honest
"not a known spot" rather than a guess; the [failure gallery](failures.md)
shows why. "Right" counts an answer within the same site (places under
250 m apart, like a monument and its gate) as one answer
([ADR-018](adr/0018-calibrated-not-a-known-spot.md)).

**Photos like testers upload** ([evals/views_eval.py](../evals/views_eval.py),
measured on the 1 December model and the 672-photo version of test set v3):
a person standing in front, Recall@1 38.0%; a cinema screenshot (2.39:1 with
black bars), Recall@1 24.1%.

Sources: [evals/results/dinov2-small-ft-people.md](../evals/results/dinov2-small-ft-people.md)
and [dinov2-small-ft-film-v3.md](../evals/results/dinov2-small-ft-film-v3.md),
made by `evals/run_eval.py`. The earlier step-by-step ablation on test set v2
(off-the-shelf → fine-tuned → film look) is in
[evals/results/ablation.md](../evals/results/ablation.md).

## Self-labelling loop (simulated, Mumbai test set v1.2)

Visitor photos join the search only when keypoints confirm the spot (ADR-023). Simulated on the frozen test set, split by photographer: 189 "visitor" photos go through the loop, and 87 held-out photos score it. Sources: `evals/results/self-label-sim-dinov2-small-ft-people-v1.2*.json` (`make self-label-sim`, `ARGS=--thin 3`).

| Gallery | Labels | Added | Wrong | Held-out R@1 |
|---|---|---|---|---|
| split (1,234) | before | - | - | 90.8% |
| split | model, no checks | 189 | 31 | 89.7% |
| split | model + gates | 112 | 0 | 92.0% |
| 3 per spot (342) | before | - | - | 67.8% |
| 3 per spot | model, no checks | 189 | 60 | 71.3% |
| 3 per spot | model + gates | 64 | 2 | 71.3% |
| 3 per spot | thumbs + gates | 62 | 0 | 71.3% |

The gates remove nearly every wrong label. The recall gain (+1 to +3.5 points) is within the confidence interval for now.

## Speed and size

Production Docker image, limited to 2 CPUs and 2 GB like the free server,
40 photos one at a time:

| Model | p50 | p95 | Memory | Bundle |
|---|---|---|---|---|
| **fp32 (live)** | **81 ms** | **88 ms** | 327 MB | 116 MB |
| int8 (ready, not live) | 45 ms | 49 ms | 159 MB | 47 MB |

int8 is 1.8× faster but costs about a point of accuracy, so fp32 stays live
until traffic needs the speed ([ADR-007](adr/0007-onnx-int8-on-free-cpu.md)).
Source: [evals/results/quantization.json](../evals/results/quantization.json).

**Live on Render's free plan** (0.1 CPU, 512 MB, since 7 December,
[ADR-021](adr/0021-render-free-for-the-api.md)). On 9 December, 15 test photos
were sent one at a time from the author's laptop to the live API:

| | p50 | p95 |
|---|---|---|
| Model time (reported by the API) | 1.14 s | 1.37 s |
| Whole search, upload to answer | 1.7 s | 2.3 s |
| First search after the server sleeps (15 idle minutes) | 25.5 s | |

A keep-warm ping during Indian daytime means most visitors don't wait for the
server to wake.

## On the live site

| | |
|---|---|
| Places | 238 in Mumbai (4,035 credited Commons photos) |
| Films and series | 282, 274 with a poster |
| People | 2,057 |
| Filming links | 312, at 20 places |
| City | Mumbai only ([ADR-024](adr/0024-mumbai-only.md)) |

Counted from the live database on 10 December 2026. The weekly job adds to
these every Monday.

**The film side is thinner than the photo side.** 203 of the 312 filming
links say only "shot in Mumbai", because the source (Wikipedia's "Films shot
in Mumbai" category) names the city, not the spot. Only 18 individual spots
list a film. Finding the exact spot needs a scene-level source: article
reading (`extract.py --mumbai`) and add-a-spot feed the review queue.

**Real uploads so far** (`make live-report`, last 90 days): 32 searches with
the previous model, 62.5% answered, p50 85 ms. This is mostly testing by the
author, so it isn't a measure of quality yet; it becomes one after friend
testing.

## Web app (Lighthouse, phone settings)

| Page | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| Home, Explore, Near me | 100 | 100 | 100 | 100 |
| A place | 87 | 100 | 100 | 100 |
| A title | 85 | 100 | 100 | 100 |

Place and title pages wait on a large photo over slow 4G. The map library
(about 1 MB) loads only when someone taps "Show map", which took phone
blocking time from 1.1 s to 30 ms.

## Tests and checks

| | |
|---|---|
| Python tests (pipeline, model, API, database) | 301 |
| Web tests (Vitest + Testing Library) | 114 |
| Database checks in CI | Every migration applied to PostGIS; row-level security and privacy tested |
| Model gate | 60-photo smoke eval on every PR; Recall@5 may not drop more than 3 points |
| Security | gitleaks and GitGuardian secret scans, dependency audit, on every PR |

## How the live model got here (earlier releases)

### 1 December retrain: more Indian places, people in front

Testers uploaded selfies at Marine Drive and screenshots from films, and the live model said "not a known spot" to all of them. This release adds Delhi, Agra, Hyderabad, Udaipur and Jodhpur, about twice the reference photos for Indian places (8,300 photos of 916 places), and trains with a person-shaped figure in front of 35% of training photos, so a person in the frame stops mattering. Both models were scored on the same new test set (v3, above). Full reports: [new](../evals/results/dinov2-small-ft-people.md), [previous](../evals/results/dinov2-small-ft-film-v3.md), [selfies and screenshots](../evals/results/dinov2-small-ft-people-views.md).

| Test photos | Measure | Previous model | New model |
|---|---|---|---|
| Site photos | Recall@1 | 38.0% (33 to 43) | **40.3%** (36 to 45) |
| Site photos | Recall@5 | 54.5% | **55.4%** |
| Simulated film look | Recall@1 | 31.4% | **34.2%** |
| Person in front (selfie) | Recall@1 | 36.3% | **38.0%** |
| Cinema screenshot (2.39:1, bars) | Recall@1 | 25.0% | 24.1% |
| All | Right answers when it answers | 71.3% | **83.2%** |
| All | Unknown places caught | 87.9% | **94.0%** |
| By city, Recall@1 | Delhi / Mumbai / Hyderabad | 44.6% / 44.7% / 28.8% | **51.8%** / **45.7%** / 28.8% |

- **It's better at what testers did most:** plain and selfie photos, and it's much more often right when it answers (83% against 71%).
- **Cinema screenshots didn't improve.** Recall@1 is flat (24% against 25%, within the margin). Trimming black bars and looking at three squares instead of the centre ([ml/views.py](../ml/views.py)) was measured too and didn't help either, so it isn't shipped. Real film frames for training are the next step.
- **Gains are modest and the intervals overlap.** It was released because it's ahead on every measure except screenshots, cleared the release gates (Recall@5 floor and the 60-photo smoke test), and holds back better.

### Tried on 8 December, not shipped: Google Landmarks v2 and int8

Both runs were scored against the live model on the same v3 test set. Full reports: [live](../evals/results/dinov2-small-ft-people.md), [with GLDv2](../evals/results/dinov2-small-ft-people-gldv2.md), [int8](../evals/results/dinov2-small-ft-people-int8.md) and [int8 size and speed](../evals/results/quantization-people.json).

The GLDv2 run kept the same settings and added 20,521 credited Google Landmarks v2 photos of 3,256 other landmarks as training-only classes. Landmarks that are one of our places, and near-duplicates of our photos, were dropped ([ml/external.py](../ml/external.py)).

| Measure | Live (fp32) | + GLDv2 | Live, int8 |
|---|---|---|---|
| Recall@1 · site | 40.1% (35 to 45) | 40.8% (36 to 45) | 39.9% |
| Recall@5 · site | **56.0%** | 55.4% | 54.2% |
| Recall@1 · film look | 33.9% | 32.8% | 34.2% |
| Right answers at the 80% target | **80.9%** | 74.5% | 78.0% |
| Unknown places caught | **93.0%** | 89.5% | 91.8% |
| Time per photo (2 CPU threads) | 90 ms | 90 ms | **50 ms** |
| Model size | 88 MB | 88 MB | **25 MB** |

- **GLDv2 didn't help.** Recall@1 is level within the margin, film-look recall dropped about a point, and "not a known spot" got weaker: 74.5% right answers against an 80% target, and 25.5% wrong-but-confident against 19.1%. The extra landmarks are mostly European and American buildings, unlike our Indian street scenes and film locations. The live model stays.
- **int8 on the live model** shows the same picture as before: 1.8× faster and 3.5× smaller for about a point of accuracy. Render's free plan answers in 1.6–4 s, mostly network and its 0.1 CPU, so the 40 ms saved isn't worth that point. It stays ready but isn't shipped.

### Ablation (on test set v2)

**Test set v2:** 431 photos of 125 held-out places, plus 201 photos of places not in the database (632 images). Brackets show 95% confidence intervals. Full report: [evals/results/ablation.md](../evals/results/ablation.md), generated by `evals/ablations.py` from the saved results.

| Step | Recall@1 · site | Recall@5 · site | Recall@1 · film look | Recall@5 · film look |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 32.0% (28 to 36) | 43.9% (39 to 48) | 28.1% (24 to 32) | 40.1% (35 to 45) |
| + fine-tuned (Multi-Similarity) | 33.9% (29 to 39) | 47.8% (43 to 53) | 27.8% (23 to 32) | 43.4% (39 to 48) |
| + film-look augmentations | 35.5% (31 to 40) | 49.9% (45 to 55) | 28.5% (24 to 33) | 44.5% (40 to 49) |
| + keypoint re-ranking (not shipped, see ADR-017) | 36.4% (32 to 41) | 49.9% (45 to 55) | 30.4% (26 to 35) | 44.5% (40 to 49) |
| + int8 quantised (ready, not shipped, see ADR-007) | 34.1% (30 to 39) | 49.2% (45 to 54) | 27.8% (24 to 32) | 42.9% (38 to 48) |

**Saying "not a known spot" (calibrated so answers are right at least 80% of the time):**

| Step | Right answers (test) | Known photos answered correctly | Unknown caught | Calibration error |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 82.3% | 18.3% | 95.5% | 0.034 |
| + fine-tuned (Multi-Similarity) | 74.8% | 20.0% | 92.5% | 0.038 |
| + film-look augmentations | 80.2% | 21.6% | 94.5% | 0.046 |

**What the numbers say:**
- **Calibration (milestone 18) made answers trustworthy.** Before, 57.5% of answers were wrong. Now three search signals become a probability, calibrated on val, and ShotSpot answers only when it should be right at least 80% of the time. On test, 80.2% of answers are right, 94.5% of unknown places get "not a known spot", and the calibration error is just 0.046. The trade-off is that it answers about a quarter of known-place photos (see [ADR-018](adr/0018-calibrated-not-a-known-spot.md)).
- **Recall improves modestly.** Recall@5 on site photos rose 6 points (44% → 50%), and its confidence intervals barely overlap. The Recall@1 gain (+3.5) is within the intervals, so it's not certain yet.
- **Before calibration, fine-tuning had already made "not a known spot" safer.** With one threshold on raw similarity, it caught 70% of unknown places (up from 43%) and confident wrong answers fell from 71% to 58%.
- **A correction.** On the smaller v1 test set (123 photos), film-look Recall@1 seemed to rise from 31.7% to 39.0%. On v2 (431 photos) it's flat (28% → 28.5%), so that gain was mostly chance. The film-frame gap is still open; real film frames and keypoint re-ranking are next.
- **By city:** Jaipur 83% and Mumbai 56% Recall@1 are strong; Goa (10%, only 10 test photos) was the weakest.
- **Keypoint re-ranking (ALIKED + LightGlue + MAGSAC) was built and measured, but isn't switched on.** On the same search it fixed 15 answers and broke 11 (+0.9 points, within the margin), made "not a known spot" weaker, and costs +0.46 s per photo. Commons photos of one place are often taken from very different angles, so few points line up. See [ADR-017](adr/0017-keypoint-reranking-not-shipped-yet.md).
- **int8 quantization was built and measured.** It's 1.8× faster (45 ms against 81 ms per photo on 2 CPUs), uses half the memory, and the model is 3.5× smaller, but it consistently costs about one point of accuracy. Both are already fast, so fp32 stays live and int8 is ready for when traffic grows ([ADR-007](adr/0007-onnx-int8-on-free-cpu.md)).
- **In production, every photo is indexed** (8,616 photos of 924 places), not just the evaluation's reference set. Held-out photos only exist to measure the model honestly.

Film frames and site photos are reported separately, because the gap between them is the problem this project sets out to close.
