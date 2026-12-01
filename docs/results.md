# Results

Every number on this page comes from a file in this repository, and the
script that made it is named next to it.

## Recognising a place

**Test set v2** is place-held-out: 431 photos of 125 places the model never
saw in training or tuning, plus 201 photos of places that aren't in the
database at all. Brackets show 95% confidence intervals.

| Model | Recall@1 | Recall@5 | Recall@5 · film look | Median distance error |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 32.0% (28 to 36) | 43.9% (39 to 48) | 40.1% (35 to 45) | 7.2 km |
| **Fine-tuned + film-look (live)** | **35.5% (31 to 40)** | **49.9% (45 to 55)** | **44.5% (40 to 49)** | **4.9 km** |

**"Not a known spot"**, calibrated on val so answers are right at least 80%
of the time:

| | Live model on test |
|---|---|
| Answers that are right | **80.2%** |
| Unknown places that get "not a known spot" | **94.5%** |
| Known-place photos answered (and right) | 21.6% |
| Calibration error (lower is better) | 0.046 |

It answers about a quarter of known-place photos. The rest get an honest
"not a known spot" rather than a guess; the [failure gallery](failures.md)
shows why.

Source: [evals/results/ablation.md](../evals/results/ablation.md), made by
`evals/ablations.py` from the saved results of `evals/run_eval.py`.

## Speed and size

Production Docker image, limited to 2 CPUs and 2 GB like the free server,
40 photos one at a time:

| Model | p50 | p95 | Memory | Bundle |
|---|---|---|---|---|
| **fp32 (live)** | **81 ms** | **88 ms** | 327 MB | 107 MB |
| int8 (ready, not live) | 45 ms | 49 ms | 159 MB | 47 MB |

int8 is 1.8× faster but costs about a point of accuracy, so fp32 stays live
until traffic needs the speed ([ADR-007](adr/0007-onnx-int8-on-free-cpu.md)).
Source: [evals/results/quantization.json](../evals/results/quantization.json).

## On the live site

| | |
|---|---|
| Places | 925 (6,952 credited Commons photos) |
| Films and series | 2,302 |
| People | 23,149 |
| Filming shots | 2,672 |
| Cities | Mumbai, Jaipur, Goa, Los Angeles, Seoul |

Counted from the live database on 1 December 2026. The weekly job adds to
these every Monday.

**Real uploads so far** (`make live-report`, last 90 days): 32 searches with
the current model, 62.5% answered, p50 85 ms. This is mostly testing by the
author, so it isn't a measure of quality yet; it becomes one after friend
testing ([testing-with-friends.md](testing-with-friends.md)).

## Web app (Lighthouse, phone settings)

| Page | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| Home (EN and HI), Explore, Near me | 100 | 100 | 100 | 100 |
| A place | 87 | 100 | 100 | 100 |
| A title | 85 | 100 | 100 | 100 |

Place and title pages wait on a large photo over slow 4G. Details and the
fixes behind these numbers: [testing-with-friends.md](testing-with-friends.md).

## Tests and checks

| | |
|---|---|
| Python tests (pipeline, model, API, database) | 219 |
| Web tests (Vitest + Testing Library) | 100 |
| Database checks in CI | Every migration applied to PostGIS; row-level security and privacy tested |
| Model gate | 60-photo smoke eval on every PR; Recall@5 may not drop more than 3 points |
| Security | gitleaks and GitGuardian secret scans, dependency audit, on every PR |
