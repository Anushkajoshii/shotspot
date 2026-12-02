# ADR-018: Calibrated "not a known spot"

**Status:** Accepted · **Date:** 2026-11-29 · Implements ADR-004

## The problem
ShotSpot used one threshold on raw similarity to decide between an answer and "not a known spot". On test set v2 that gave a bad trade: it answered half of the known-place photos, but **57.5% of its answers were wrong**, and it let 30% of unknown places through.

## What we found
Raw similarity is a weak signal of "is this right?" (AUROC 0.74 on val). The **margin** between the best place and the second-best place is much stronger (0.83).

## What we chose
- Combine three cheap search signals (similarity, margin, and the share of top photo hits that belong to the best place) into a **probability that the answer is right**, using a logistic regression fitted on **val**. That's `ml/calibrate.py`.
- Choose the probability threshold on val for a **target precision**, by default 80%: when ShotSpot answers, it should be right at least 4 times out of 5.
- The API returns that probability as `confidence`, capped at 99%, and answers only above the threshold. The calibrator travels in the bundle manifest, so model, index and calibration always match (ADR-006).

## Results on test (never used for fitting or choosing)
| | Before (raw threshold) | After (calibrated, 80% target) |
|---|---|---|
| Answers that are right | 42.5% | **80.2%** |
| Unknown places caught | 70.1% | **94.5%** |
| Known photos answered | 49.9% | 24.4% |
| Calibration error (ECE) | n/a | **0.046** |

Other targets on test: 70% gives 74.2% right answers with 27.4% answered; 90% gives 86.4% right with 17.2% answered.

## Trade-off
ShotSpot now answers fewer photos, but when it answers it's usually right, and it rarely pretends to know an unknown place. For a product people should trust, a confident wrong answer costs more than "not a known spot". As recall improves (more photos, real film frames), the same 80% promise will let it answer more.

The target is one setting: `run_eval.py --target-precision`, then re-bundle.

## Update 2026-12-02: one site, one answer
The margin used to be the gap to the second place. Next to each other, the
Qutb Minar, the Qutb complex and the Iron Pillar are separate places but one
site, so a clear daytime photo of the Minar scored a tiny margin and was held
back. The margin is now measured against the best place more than 250 m away
(`SAME_SITE_KM`). On test it is neutral (80.9% right answers, 26.9% answered);
for photos of sites with several entries it removes false doubt. Bundles
record `same_site_km` in their calibration, so older ones still work as
fitted.
