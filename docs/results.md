# Results

Every number on this page comes from a file in this repository, and the
script that made it is named next to it.

## Recognising a place

**Test set v3** is place-held-out: 424 photos of 133 places the model never
saw in training or tuning, plus 248 photos of places that aren't in the
database at all, across nine cities. Brackets show 95% confidence intervals.
The previous model was re-scored on the same photos, so the two rows compare
fairly.

| Model | Recall@1 | Recall@5 | Recall@1 · film look | Median distance error |
|---|---|---|---|---|
| Previous: fine-tuned + film look | 38.0% (33 to 43) | 54.5% (50 to 59) | 31.4% | 4.9 km |
| **Live: + people in front, more Indian photos** | **40.3% (36 to 45)** | **55.4% (51 to 60)** | **34.2%** | **3.5 km** |

**Photos like testers upload** ([evals/views_eval.py](../evals/views_eval.py)):

| | Previous | Live |
|---|---|---|
| A person standing in front of the place, Recall@1 | 36.3% | **38.0%** |
| A cinema screenshot (2.39:1 with black bars), Recall@1 | 25.0% | 24.1% |

**"Not a known spot"**, calibrated on val so answers are right at least 80%
of the time:

| | Previous | Live model on test |
|---|---|---|
| Answers that are right | 71.3% | **83.2%** |
| Unknown places that get "not a known spot" | 87.9% | **94.0%** |
| Known-place photos answered (and right) | 30.0% | 25.7% |
| Calibration error (lower is better) | 0.058 | 0.043 |

It answers about a quarter of known-place photos. The rest get an honest
"not a known spot" rather than a guess; the [failure gallery](failures.md)
shows why.

Sources: [evals/results/dinov2-small-ft-people.md](../evals/results/dinov2-small-ft-people.md)
and [dinov2-small-ft-film-v3.md](../evals/results/dinov2-small-ft-film-v3.md),
made by `evals/run_eval.py`. The earlier step-by-step ablation on test set v2
(off-the-shelf → fine-tuned → film look) is in
[evals/results/ablation.md](../evals/results/ablation.md).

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

## On the live site

| | |
|---|---|
| Places | 1,031 (8,247 credited Commons photos) |
| Films and series | 2,458 |
| People | 22,672 |
| Filming shots | 2,862 (327 in India) |
| Cities | Mumbai, Delhi, Hyderabad, Jaipur, Agra, Udaipur, Jodhpur, Goa, Los Angeles |

Counted from the live database on 2 December 2026. The weekly job adds to
these every Monday.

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
| Python tests (pipeline, model, API, database) | 235 |
| Web tests (Vitest + Testing Library) | 99 |
| Database checks in CI | Every migration applied to PostGIS; row-level security and privacy tested |
| Model gate | 60-photo smoke eval on every PR; Recall@5 may not drop more than 3 points |
| Security | gitleaks and GitGuardian secret scans, dependency audit, on every PR |
