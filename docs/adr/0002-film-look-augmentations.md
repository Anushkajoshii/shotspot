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
