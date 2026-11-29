# ADR-017: Keypoint re-ranking is built and measured, but not switched on yet

**Status:** Accepted · **Date:** 2026-11-29 · Follows ADR-003 (find then verify)

## What we built
`ml/rerank.py` checks the top 5 candidate places for each photo:
1. ALIKED finds up to 512 keypoints per photo.
2. LightGlue pairs them.
3. MAGSAC keeps the pairs consistent with one real 3D scene (the inliers).

The final score is the similarity plus a bonus for inliers. Which signal to use and its weight were chosen on val (inliers, weight 0.2). All parts are permissively licensed.

## What we measured (test set v2: 431 photos of 125 held-out places, same search with and without re-ranking)
| | Without | With re-ranking |
|---|---|---|
| Recall@1 · site | 35.5% (31–40) | 36.4% (32–41) |
| Recall@1 · simulated film look | 28.5% | 30.4% |
| Answers changed | | 15 fixed, 11 broken |
| Unknown places caught | 70% | 59% |
| Extra time per photo, 2 vCPU | | +0.46 s (reference keypoints stored, ~1 GB) or +1.7 s (computed live) |

Before the full run, 80 random pairs showed why the gain is small: keypoints separate same-place from different-place photos only moderately (AUROC 0.72). Commons photos of one "place" are often taken from very different angles, so few points can line up, while repetitive buildings (arches, windows) can match the wrong place.

## Decision
**Don't switch re-ranking on in production yet.** The gain is within the margin of error, it makes "not a known spot" weaker, and it costs about half a second per photo plus about 1 GB of stored keypoints. The code, tests and evaluation stay, and the ablation report keeps the row.

## When to revisit
- With **real film frames** in the test set, where geometry could matter more than on Commons photos.
- With **more reference photos per place**, covering more viewpoints.
- As a **second opinion only for close calls** (when the top two places are within a small margin), which would cut the cost by about 80%.
