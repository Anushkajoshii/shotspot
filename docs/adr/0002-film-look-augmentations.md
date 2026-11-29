# ADR-002: Film-look augmentations

**Status:** Accepted, implemented in `ml/film_augment.py` (milestone 15) · **Date:** 2026-11-28

## The problem
Our reference photos are tourist snaps from Wikimedia Commons. User uploads are often film frames: colour-graded, letterboxed, lit for drama, shot at night. A model trained only on snaps does worse on frames.

## What we chose
While training, we make snaps look like film: teal-orange grading, letterbox crops, film grain, motion blur, night tints and lens vignettes.

## Why
It is cheap, needs no extra data, and targets the exact gap we care about. It is the main original idea in ShotSpot, so it gets its own row in the ablation table, with film frames and site photos reported separately.

## What it costs us
Too much augmentation can hurt plain photos. The ablation table will show if that happens.

## Result (milestones 15–16)
On test set v2 (431 photos of 125 held-out places), training with film-look augmentations gave:
- **Site photos:** Recall@5 44% → 50%, and Recall@1 32% → 35.5% (the Recall@1 change is within the confidence interval).
- **"Not a known spot":** unknown places caught 43% → 70%, and confident wrong answers 71% → 58%.
- **Simulated film look:** Recall@1 was flat (28% → 28.5%), while Recall@5 rose 40% → 44.5%. An earlier, larger film-look gain seen on the 123-photo v1 test set didn't hold up on v2.

So the augmentations help, mostly with recall in the top 5 and with safety. The film-frame gap needs real film frames to measure, and keypoint verification to close.
