# Ablation report

**Test set v2:** 431 photos of 125 held-out places (never used in training or for choosing settings), plus 201 photos of places not in the database. **Film look** is the same photos with a fixed simulated film treatment. Brackets show 95% confidence intervals (bootstrap over test photos): when two intervals overlap a lot, the difference may be chance.

## Recognising known places

| Step | Recall@1 · site | Recall@5 · site | Recall@1 · film look | Recall@5 · film look |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 32.0% (28 to 36) | 43.9% (39 to 48) | 28.1% (24 to 32) | 40.1% (35 to 45) |
| + fine-tuned (Multi-Similarity) | 33.9% (29 to 39) | 47.8% (43 to 53) | 27.8% (23 to 32) | 43.4% (39 to 48) |
| + film-look augmentations | 35.5% (31 to 40) | 49.9% (45 to 55) | 28.5% (24 to 33) | 44.5% (40 to 49) |
| + keypoint re-ranking (not shipped, see ADR-017) | 36.4% (32 to 41) | 49.9% (45 to 55) | 30.4% (26 to 35) | 44.5% (40 to 49) |
| + int8 quantised | coming | | | |

## Saying "not a known spot"

| Step | Unknown places caught | Wrong but confident | Known photos answered | AUROC |
|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 42.8% | 71.3% | 74.2% | 0.63 |
| + fine-tuned (Multi-Similarity) | 65.2% | 58.0% | 54.5% | 0.61 |
| + film-look augmentations | 70.1% | 57.5% | 49.9% | 0.62 |
| + keypoint re-ranking (not shipped, see ADR-017) | 58.7% | 61.4% | 63.1% | 0.64 |

## Recall@1 by city (site photos)

| Step | Goa | Jaipur | Los Angeles | Mumbai | Seoul |
|---|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 0.0% (n=10) | 83.3% (n=12) | 31.5% (n=143) | 57.1% (n=63) | 23.2% (n=203) |
| + fine-tuned (Multi-Similarity) | 0.0% (n=10) | 75.0% (n=12) | 35.0% (n=143) | 55.6% (n=63) | 25.6% (n=203) |
| + film-look augmentations | 10.0% (n=10) | 83.3% (n=12) | 35.0% (n=143) | 55.6% (n=63) | 28.1% (n=203) |
| + keypoint re-ranking (not shipped, see ADR-017) | 10.0% (n=10) | 91.7% (n=12) | 36.4% (n=143) | 54.0% (n=63) | 29.1% (n=203) |

## Latency (load + embed + search, one photo at a time, CPU)

| Step | p50 | p95 |
|---|---|---|
| Off-the-shelf DINOv2-small | 39 ms | 57 ms |
| + fine-tuned (Multi-Similarity) | 39 ms | 71 ms |
| + film-look augmentations | 40 ms | 51 ms |
| + keypoint re-ranking (not shipped, see ADR-017) | + 458 ms on 2 vCPU | (reference keypoints stored) |
