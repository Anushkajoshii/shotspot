# Ablation report

**Test set v2:** 431 photos of 125 held-out places (never used in training or for choosing settings), plus 201 photos of places not in the database. **Film look** is the same photos with a fixed simulated film treatment. Brackets show 95% confidence intervals (bootstrap over test photos): when two intervals overlap a lot, the difference may be chance.

## Recognising known places

| Step | Recall@1 · site | Recall@5 · site | Recall@1 · film look | Recall@5 · film look |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 32.0% (28 to 36) | 43.9% (39 to 48) | 28.1% (24 to 32) | 40.1% (35 to 45) |
| + fine-tuned (Multi-Similarity) | 33.9% (29 to 39) | 47.8% (43 to 53) | 27.8% (23 to 32) | 43.4% (39 to 48) |
| + film-look augmentations | 35.5% (31 to 40) | 49.9% (45 to 55) | 28.5% (24 to 33) | 44.5% (40 to 49) |
| + keypoint re-ranking (not shipped, see ADR-017) | 36.4% (32 to 41) | 49.9% (45 to 55) | 30.4% (26 to 35) | 44.5% (40 to 49) |
| + int8 quantised (ready, not shipped, see ADR-007) | 34.1% (30 to 39) | 49.2% (45 to 54) | 27.8% (24 to 32) | 42.9% (38 to 48) |

## Saying "not a known spot" (calibrated for 80% right answers)

Each model's answers are calibrated on val so that, when it answers, it should be right at least this often. The fair comparison is how much each model can answer while keeping that promise.

| Step | Right answers (test) | Known photos answered correctly | Unknown caught | Calibration error |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 82.3% | 18.3% | 95.5% | 0.034 |
| + fine-tuned (Multi-Similarity) | 74.8% | 20.0% | 92.5% | 0.038 |
| + film-look augmentations | 80.2% | 21.6% | 94.5% | 0.046 |
| + int8 quantised (ready, not shipped, see ADR-007) | 78.1% | 20.6% | 93.5% | 0.025 |

### Before calibration (one threshold on raw similarity)

| Step | Unknown places caught | Wrong but confident | Known photos answered |
|---|---|---|---|
| Off-the-shelf DINOv2-small | 42.8% | 71.3% | 74.2% |
| + fine-tuned (Multi-Similarity) | 65.2% | 58.0% | 54.5% |
| + film-look augmentations | 70.1% | 57.5% | 49.9% |
| + keypoint re-ranking (not shipped, see ADR-017) | 58.7% | 61.4% | 63.1% |
| + int8 quantised (ready, not shipped, see ADR-007) | 65.7% | 59.9% | 54.5% |

## Recall@1 by city (site photos)

| Step | Goa | Jaipur | Los Angeles | Mumbai | Seoul |
|---|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 0.0% (n=10) | 83.3% (n=12) | 31.5% (n=143) | 57.1% (n=63) | 23.2% (n=203) |
| + fine-tuned (Multi-Similarity) | 0.0% (n=10) | 75.0% (n=12) | 35.0% (n=143) | 55.6% (n=63) | 25.6% (n=203) |
| + film-look augmentations | 10.0% (n=10) | 83.3% (n=12) | 35.0% (n=143) | 55.6% (n=63) | 28.1% (n=203) |
| + keypoint re-ranking (not shipped, see ADR-017) | 10.0% (n=10) | 91.7% (n=12) | 36.4% (n=143) | 54.0% (n=63) | 29.1% (n=203) |
| + int8 quantised (ready, not shipped, see ADR-007) | 10.0% (n=10) | 75.0% (n=12) | 32.9% (n=143) | 52.4% (n=63) | 28.1% (n=203) |

## Latency (load + embed + search, one photo at a time, CPU)

| Step | p50 | p95 |
|---|---|---|
| Off-the-shelf DINOv2-small | 64 ms | 154 ms |
| + fine-tuned (Multi-Similarity) | 41 ms | 63 ms |
| + film-look augmentations | 44 ms | 75 ms |
| + keypoint re-ranking (not shipped, see ADR-017) | + 458 ms on 2 vCPU | (reference keypoints stored) |
| + int8 quantised (ready, not shipped, see ADR-007) | 34 ms | 64 ms |

## int8 vs fp32 in the production image (2 CPUs)

| | fp32 | int8 |
|---|---|---|
| Time per photo, p50 / p95 | 81 / 88 ms | 45 / 49 ms |
| Memory in use | 327 MB | 159 MB |
| Model bundle | 107 MB | 47 MB |
| fp32 vs int8 embeddings, mean cosine | | 0.986 |

Decision: fp32 stays in production; int8 bundle built, checked and uploaded, ready to switch (ADR-007).
