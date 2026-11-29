# ADR-003: Two stages, find then verify

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
1. **Find:** a fine-tuned DINOv2 or SigLIP embedding plus FAISS returns the top 50 candidate photos.
2. **Verify:** ALIKED keypoints + LightGlue matching + RANSAC check that the geometry of the upload really matches each candidate. Candidates are re-ranked by the number of geometric inliers.

## Why
Embeddings are fast but can confuse two similar-looking beaches. Keypoint matching is slow but very sure. Doing it on only 50 candidates gives us both.

ALIKED and LightGlue have permissive licences. We avoid SuperPoint because its weights are non-commercial only.

## What it costs us
Stage 2 adds latency on a free CPU. We will measure it and limit how many candidates we verify.

## Update (milestone 17)
Built and measured. On test set v2 the gain was within the margin of error (+0.9 points Recall@1) at +0.46 s per photo, so it isn't switched on yet. See ADR-017.
