# ADR-023: Visitor photos grow the search, once keypoints confirm the spot

**Status:** accepted, 10 December 2026

## Context

How well ShotSpot knows a spot depends on how many photos of it the index
holds: under 5 photos, about a third of photos are recognised first time; 10
or more, 85-92% (ADR-022). After the Mumbai collection, 67 of 200 Mumbai spots
still have under 5, and free photo search has nothing more for them.

Visitors keep photographing exactly those spots, and since ADR-020 they can
give us a photo with a tick. But nobody labels anything (ADR-022: 25 searches,
1 thumbs rating), so the label has to come from somewhere else. The obvious
answer, letting the model label its own photos (self-training), adds its
mistakes to the index, and the next search repeats them with more confidence.

## Decision

A self-labelling loop (`ml/self_label.py`, `make self-label`) labels each
photo kept under the new consent wording. The label is checked by something
that doesn't come from the embedding model.

1. **A claimed spot**, from the strongest signal there is. A thumbs up confirms
   the model's answer. After a thumbs down, only the person's own words count:
   a hint that names exactly one catalogue place. With no thumbs, the model's
   own answer is used.
2. **Gates.** All must pass:
   - CLIP says the photo shows a place, not people or a sign.
   - It is not a near-copy of an indexed photo.
   - ALIKED + LightGlue + MAGSAC find at least 50 inliers against the claimed
     spot's Commons photos.
   - No rival spot (the next 2 by embedding) reaches half as many inliers.
   - It is not a repeat of a photo accepted earlier in the same run.
   - The spot has taken fewer than 5 photos in this run.
3. **Into the next release.** Accepted photos are embedded with the released
   ONNX model and written to `data/kept/index_extra.npz`. The next
   `make bundle-release` adds them. `make promote` must still pass its full
   eval and smoke gates before anything goes live.

The inlier threshold and the rival rule are the ones used for the Mumbai test
set labels (`evals/mumbai_labels.py`), where eye checks found that chance
matches reach about 45 inliers and real ones about 100. The keypoint check
doesn't share the embedding model's mistakes. When the model is confidently
wrong, the geometry doesn't agree, so the photo isn't accepted.

**Consent.** The old box said "only to train the model". Joining the search
is a new use, so the wording now says it, and `upload_log.keep_terms`
(migration 0020) records which wording each photo was kept under. The loop
only downloads and uses photos with terms 2 or later. The 10 photos kept
before this change are never used by it.

**Deletion.** Every run starts from the photos kept today:

- A photo the person deleted, or one older than 6 months, is gone from the
  bucket, so it is also deleted from `data/kept/` and left out of the next
  `index_extra.npz` and the next release.
- Keypoint features of a kept photo are never cached.
- Index ids are `k` + a SHA-256 of the upload id, so a bundle never carries
  the id that can delete a photo.
- Older bundles in the private model store, kept for rollback, still hold
  the vectors they were released with.

## Evidence

The loop is measured on the frozen Mumbai test set v1.2
(`evals/self_label_sim.py`; results in `evals/results/self-label-sim-*.json`).
Real kept photos are still too few to measure on.

How the simulation works:

- Test photos are split by photographer: half are "visitors" fed to the loop,
  half are held out to score the gallery before and after.
- No photographer is on both sides, and a near-copy of a held-out photo is
  never added.
- The model never abstains in the simulation, which gives the gates more
  wrong labels to catch than live traffic would.

Two galleries: the frozen split gallery (1,234 photos), and the same
gallery cut to 3 photos per spot (`--thin 3`, 342 photos), where every spot
is a thin spot. There were 189 visitor photos and 87 held out, from 34 spots.

| Who labels | Gallery | Added | Wrong labels | Held-out R@1 | Fixed / broken |
|---|---|---|---|---|---|
| none (before) | split | - | - | 90.8% | - |
| model, no checks | split | 189 | **31** (84% right) | 89.7% | 1 / 2 |
| model + gates | split | 112 | **0** | 92.0% | 2 / 1 |
| thumbs + gates | split | 112 | 0 | 92.0% | 2 / 1 |
| none (before) | 3 per spot | - | - | 67.8% | - |
| model, no checks | 3 per spot | 189 | **60** (68% right) | 71.3% | 6 / 3 |
| model + gates | 3 per spot | 64 | **2** (97% right) | 71.3% | 4 / 1 |
| thumbs + gates | 3 per spot | 62 | 0 | 71.3% | 4 / 1 |
| thumbs + hints + gates | 3 per spot | 64 | 0 | 71.3% | 4 / 1 |

What this shows:

- **The gates are what make self-training safe.** Without them, one label in
  six (full gallery) or one in three (thin gallery) is wrong, and wrong labels
  break held-out photos that were right. With them, no wrong labels with the
  full gallery and 2 of 64 with 3 photos per spot. With thumbs, none at all.
- **The gain is small and not yet significant.** It is +1 to +3.5 points
  (confidence intervals overlap). On the thin gallery, the gated loop gets the
  same gain as adding everything, with half the breakage.
- **The gates are strict where it hurts most.** With only 3 Commons photos of
  a spot to check against, 106 of 189 photos weren't verified. Thin spots are
  the hardest to confirm. The loop trades volume for being right, which is
  the trade this project has made everywhere else (ADR-004).

## Consequences

- The loop runs on the author's computer: it needs the Commons photos to
  check against, and the ALIKED and LightGlue weights. Render's free 0.1 CPU
  couldn't run keypoint checks anyway.
- A photo joins the search at the next release, not the moment it's given.
  Removal is the same: a deleted photo leaves the live search at the next
  release.
- Labels are only as wide as the catalogue. A photo of a spot ShotSpot
  doesn't know yet can't be added, however good it is.
- Partners are Commons photos only, the anchor the Mumbai labels use.
  Accepted visitor photos never verify other visitor photos, so a wrong label
  can't spread.
