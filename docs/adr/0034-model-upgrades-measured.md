# ADR-034: Model upgrades (M16), measured: a keypoint second opinion works but needs more than the free server

**Status:** accepted, 12 December 2026. Build plan M16.

## Where the live model goes wrong

On the Mumbai test set (276 photos, leave one photographer out) the live
bundle names the wrong spot first for 24 photos. For 16 the right spot is
second, 12 of them within 0.03 in similarity: mostly neighbours such as the
BMC building and CSMT, 30 m apart. Phase A asks for 95% Recall@1 (12 more).

## How each idea was judged

Every rule was chosen on a **dev set** first and then measured **once** on the
test set. Dev: 600 index photos that aren't test or val photos, each searched
with its photographer's photos and near-duplicates left out (the test set's own
rule). Both experiments reproduce the live 91.3% exactly before changing
anything. Code: `evals/close_calls.py`, `evals/query_crops.py`.

## 1. A keypoint second opinion, for close calls only

When the top two places are within a small gap, count keypoint inliers between
the photo and each place's 3 best index photos, and swap the two when the
runner-up has clearly more. Whether ShotSpot answers, and how sure it says it
is, are left alone, so "not a known spot" can't get weaker.

| Verifier | Rule chosen on dev | Dev (600) | Test Recall@1 | Test fixed / broken |
|---|---|---|---|---|
| none (live) | | 260 right | 91.3% | |
| ALIKED + LightGlue + MAGSAC | gap < 0.03, ≥ 20 inliers, ≥ 1.5× | 270 right (11 fixed, 1 broken) | **93.5%** | 6 / 0 |
| SIFT + MAGSAC (OpenCV) | none helps: best rule never fires | 260 right | 91.3% | 0 / 0 |

It fires on about 10% of photos and takes 0.2 s per close call on an M3 laptop.
The rule holds for gaps of 0.03 and 0.05 alike. ADR-017 measured re-ranking
every photo (+0.9 points, 15 fixed, 11 broken); asking only on close calls
keeps the fixes and drops the breakage.

**Not switched on.** ALIKED and LightGlue run on torch. Render's free plan has
512 MB and a tenth of a CPU, and the owner chose free plans only (go-live
checklist, 12 December 2026). SIFT, which would fit, doesn't separate
neighbouring spots on these photos.

## 2. Looking at more of the photo

Today a photo is shrunk to 256 px on its short side and only the centre
224 px square is embedded. Variants average several views:

| Query views | Views | Dev | Test | ms per search here (fp32 / int8) |
|---|---|---|---|---|
| centre (live) | 1 | 43.3% | 91.3% | 41 / 21 |
| centre + mirror | 2 | 44.0% | 92.0% | 81 / 42 |
| whole photo | 1 | 43.0% | 91.7% | 41 / 21 |
| centre + whole | 2 | 43.5% | 91.7% | 81 / 42 |
| left, centre, right | 3 | 43.3% | 93.5% | 122 / 63 |
| those + whole | 4 | 44.5% | 93.8% | 162 / 84 |

(Dev's absolute numbers are low: many dev photos are the odd few photos of
thin spots. What matters is whether it agrees with test.)

**Not switched on.** The side crops gain only on the test set, not on dev, so
choosing them would be choosing on the test set. Within the speed budget
(about twice today's), dev picks centre + mirror: +2 test photos, within noise
and not worth doubling the embedding time.

## 3. A finding to keep: int8 for the query only

The index can stay embedded by the full model while the live query uses the
int8 copy: test Recall@1 is unchanged (91.3%), and the embedding is 2.2×
faster. ADR-007 measured a point lost when *both* sides were int8.

## Decision

- Nothing changes in the live model this round; Mumbai's numbers stay as they are.
- The close-call check is ready (`evals/close_calls.py`, `ml/rerank.py`) for
  the day the API runs on something bigger than the free plan: it's the
  largest measured gain so far.
- Multi-crop waits for a dev set that looks more like the test set, to settle
  whether the side crops really help.

## Next for M16

Training-side ideas (neighbour hard negatives for the 12 close calls, stronger
film-look augmentation, distillation from dinov2-base) need multi-hour runs on
an 8 GB laptop. Look-alike batches were tried on 10 December and lost a point
(`train: look-alike batches…`), so neighbour negatives need a different recipe.
