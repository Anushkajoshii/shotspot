# ADR-022: One city in depth (Mumbai), not nine cities thinly

**Status:** accepted, 9 December 2026

## Context

The friend test on the freeze release (`20261209`) showed three things:

- **Nobody labels anything.** 25 searches, 1 thumbs rating. Data has to come
  in automatically.
- **Thin coverage can't be trained away.** About 8 Commons photos for each of
  924 places in 9 cities gives Recall@1 of about 40%. A photo from a new angle,
  at night or from a film has nothing close to match. Adding 20,000 Google
  Landmarks photos didn't help (results.md, 8 December).
- **Google Lens already wins at "what landmark is this?"** ShotSpot can't
  compete there and shouldn't try.

What Lens doesn't do is the film side: which film scene was shot here, where
exactly the camera stood, and how to take the same shot.

## Decision

Cover **one city in depth**: Mumbai, which has the most films shot at real,
visitable places among our cities (113 films in our database, against 74 for
Delhi; studios such as Film City excluded). Quality over quantity:

1. **Spot list** (`data_pipeline/mumbai.py`): public places a visitor can
   stand in. No studios or sets, homes, hotels or towers.
2. **Film links found automatically.** Film articles from Wikipedia's
   "Films shot in / set in Mumbai" categories are read by `extract.py
   --mumbai`. TMDB stills of those films (`data_pipeline/tmdb_stills.py`) are
   matched to spots by the model and checked, so the model finds films for
   places itself.
3. **Dense reference photos**, collected automatically: many more Commons
   photos per spot, plus street-level imagery.
4. **A real test set**: film stills and photos of covered spots, kept out of
   training, with films split so no film is in both.
5. **Then the model**: a place-recognition backbone, keypoint verification
   (which needs dense references to pay off) and camera position ("stand
   here").

The other 8 cities stay in the database, but the model, the evaluation and
the site focus on Mumbai.

## Consequences

- The headline number becomes "Recall@1 on covered Mumbai spots, including
  film frames", with a coverage map that shows which spots ShotSpot knows.
- TMDB stills are used for evaluation and training only, kept on this
  computer, never shown or committed, and credited.
- Earlier numbers (test set v3, 9 cities) stay in results.md as history.

## How each stage is chosen (added 9 December)

Use the strongest existing model for each stage, and train only where the
Mumbai test set shows that model failing. Finding the spot is a learned
retrieval model. Checking it is learned keypoint matching (ALIKED + LightGlue).
Camera position comes from VGGT-1B-Commercial or COLMAP. None of these is
replaced by a model of our own unless a measured gap calls for it. "Stand
here" for a film shot depends only on the film frame, so it is computed
offline once per frame, not on Render.

## What collecting the data showed (9 December)

- **TMDB backdrops are mostly promo close-ups.** A CLIP zero-shot filter
  (`evals/scene_filter.py`) finds a place in 134 of 5,020. Keypoints plus an
  eye check confirm **2** as a covered spot (Gateway of India in *They Call Him
  OG*, Girgaum Chowpatty in *Satya*). Real film frames therefore can't carry a
  test set yet. Trailers and fan-site screenshots would break those sites'
  terms, so they aren't used.
- **Faces fool keypoint checks.** Before the scene filter, two close-ups of
  faces (a film actor, a judge's portrait under "Bombay High Court") reached
  45 inliers. Real matches reach about 100. Both sides of every match are now
  place photos, and the bar is 50 inliers (`VERIFIED_INLIERS`).
- **GPS and heading don't put the spot in frame.** In a random sample of 24
  Mapillary photos "facing" their spot, the spot was visible in about 5. Only
  keypoint-verified street photos count.
- **Commons categories are noisy too**: museum objects, signs, nearby streets.
  1,072 of 3,738 place photos match a photo of the same spot by another
  photographer (the cleaning used for Google Landmarks v2 "clean"). Eye check:
  about 15 of 16 correct in the weakest verified band.
- **Leak caught:** 157 candidate test photos were in the data today's model
  was trained or chosen on. They are excluded.

## Test set v1.1 and baseline (10 December)

`evals/mumbai_eval.py`. Commons photos are split by photographer and Mapillary
photos by sequence (40% test, 10% val, 50% train). 15% of spots are held out
entirely as "unknown". The threshold is picked on val. A spot gets at most 3
queries per photographer. Model: `dinov2-small-ft-people`, the live model, not
retrained. Gallery: 1,234 photos of 138 spots.

| Test queries | Photos | Spots | Recall@1 (95% CI) | Right within 300 m | Recall@5 |
|---|---|---|---|---|---|
| Photos (verified) | 300 | 53 | **81.3%** (76.7–85.7) | 88.0% | 92.3% |
| Same photos with a film look | 300 | 53 | **76.7%** (71.3–81.3) | 83.0% | 91.0% |
| Street photos (verified) | 21 | 7 | 61.9% (42.9–81.0) | 100% | 100% |

Unknown spots: 22 test photos, all caught at the val threshold, AUROC 0.94.
15% of the answers given were wrong.

v1 had no cap. 27 of its 28 "Nariman Point" test photos were one
photographer's burst of near-identical skyline shots, all answered "Powai
Lake". One hard photo counted 27 times, about a third of all misses. v1 read
76.3% on the same model.

Real film frames: the Gateway frame is ranked first, by a clear margin (0.78
against 0.56). The *Satya* Chowpatty skyline is missed: Powai Lake,
Bandstand and Marine Drive come within 0.01 of each other.

Bias to keep in mind: verified queries are photos that share geometry with
another photographer's photo, so they lean easier than a random upload. 2,204
place photos with no match are kept for training but never tested.

## First Mumbai training run: not shipped (10 December)

Starting from the live model, `ml.train` ran with Multi-Similarity loss and
look-alike batches (`--hard-negatives 5`). Each batch holds a seed place and
its 5 nearest places by centroid, re-mined every epoch, with 75% of seeds from
Mumbai. Training data: Mumbai train photos, plus the earlier 9-city training
photos as extra negatives (5,696 photos, 552 places).

| Test (v1.1) | Live model | Fine-tuned |
|---|---|---|
| Photos, Recall@1 | **81.3%** | 80.3% |
| Film look, Recall@1 | **76.7%** | 75.0% |
| Street, Recall@1 | **61.9%** | 57.1% |
| Unknown AUROC | **0.94** | 0.90 |

Val rose from 79.7% to 83.9% at epoch 2, but on 118 queries that is noise.
Paired on the same test photos (v1), 13 were right only for the live model
and 11 only for the fine-tuned one. The live model stays. The plain
fine-tuning control (no look-alike batches) was not run: the error analysis
below shows the limit is data, not the loss.

## Where the errors are, and what comes next

The live model's Recall@1 on test photos, by how many gallery photos the true
spot has:

| Gallery photos of the spot | Fewer than 5 | 5–9 | 10–19 | 20 or more |
|---|---|---|---|---|
| Recall@1 | 33% (4/12) | 65% (42/65) | 85% (91/107) | 92% (107/116) |

Only 43 of 227 spots have 10 or more. Most remaining confusions are spots that
share a view: Oval Maidan, the High Court and Rajabai Tower, or the Municipal
Corporation and CSMT across the road. These are counted by "right within 300 m".

1. **Coverage is the lever.** Collect more reference photos for spots under 10,
   from more free sources (Openverse / Flickr CC, retrying the 283 Commons
   photos that failed), verified the same way.
2. **Answer with every spot in view.** A photo across Oval Maidan shows three
   spots. The product should name all of them, which is a matter of labels and
   UI, not training.
3. **Train again only when coverage has moved**, with a val set big enough
   (several hundred queries) to choose epochs.

## Test set v1.2, the production-like protocol, and collecting more photos (10 December)

**v1.2** (`evals/testset/mumbai-v1.2.json`, frozen as photo ids). It is v1.1
minus 74 queries whose photo is filed under two spots: 86 Commons files sit in
two spot categories, and some street photos stand near two spots. Such a photo
has no single right answer, so it can be in the gallery but never a query. The
live model on v1.2: **85.9%** Recall@1 on photos (81.5–89.9), **81.2%** with a
film look, 7 of 9 street photos. Freezing also caught that the split had
silently changed while a download rewrote `photos.jsonl`, so the split now
reads a dated snapshot.

**Leave one photographer out** (`--frozen ... --lopo`). The split keeps half
the photos out of the gallery, but the live index holds them all. Here each of
the same 276 test photos is searched against every place photo of the known
spots (3,395) except its own photographer's photos and near-duplicates of it.
The same live model scores **91.7%** (88.4–94.9). That's 6 points more than
with the split gallery, with no change to the model. This is the closest
number to what a visitor gets.

**More photos for thin spots** (`data_pipeline/mumbai_search.py`).

| Step | Photos |
|---|---|
| Commons downloads retried | +6 (277 still blocked by Wikimedia's throttle) |
| Search hits for 157 thin spots (Commons search 228, Openverse/Flickr CC 322) | 550 |
| ... that show a place (CLIP) | 380 |
| ... verified against a category photo of the spot | **25, for 12 spots** |

Two verification rules were tried and dropped:

- **Letting search hits verify each other** gave 83. But 20 of them only
  matched a near-duplicate of themselves (the same photo on Flickr and
  Commons). Others agreed on the wrong place: two "Bombay Stock Exchange" hits
  that both showed Rajabai Clock Tower, and "Wellington Fountain" hits showing
  the Gateway. Agreement proves the same place, not the place that was
  searched for. Only a category photo anchors the label, and a near-duplicate
  never counts as the partner.
- **Measuring the gain on the frozen test**, with gallery A against A plus the
  new photos, showed no change (85.9% → 85.1%, film look 81.2% → 81.9%).
  None of the 12 spots that gained photos is a thin spot in the test.

**Coverage today** (place photos per spot in the full index): 66 spots have 20
or more, 34 have 10–19, 45 have 5–9, 75 have 1–4 and 7 have none. Free search
hardly helps the thin spots, because there is little CC photography of them or
nothing to verify it against.

What this points to:

1. **Say which spots are covered.** About 100 spots have 10 or more photos,
   where Recall@1 is 85–92%. The app's coverage map should mark those as
   known, and the rest as "few photos yet", instead of answering about them
   with false confidence.
2. **Fill thin spots from use, not search.** A visitor's photo that the model
   matches confidently, whose GPS agrees with the spot and which keypoints
   verify, becomes a reference: the self-labelling loop.
3. **Report the production-like number.** Leave-one-photographer-out becomes
   the headline from now on. The split protocol stays for training, where val
   and test must not leak into the gallery.

## The coverage map (10 December)

The Mumbai city page now says how well photo search knows each spot, using
the bands the eval measured. The number is the spot's photos in the **live**
index:

| Pin | Meaning |
|---|---|
| Solid | 10 or more photos: "Recognised from photos" |
| Ringed | 5–9 photos: "Some photos" |
| Grey | Under 5 photos: "Few photos yet. Browse or ask instead." |

City- and area-level places get no verdict. `make coverage` writes
`places.index_photos` from the released bundle, separately from the
catalogue load, so a weekly load never resets it. A place not counted yet
shows no badge.

Against the live bundle (`dinov2-small-ft-people-20261209-all`, built
before the Mumbai collection), 67 of 200 Mumbai spots are known, 63 have
some photos and 70 have few. The Mumbai collection's 100 spots with 10+
photos are not live yet. A bundle that indexes them is the quickest way to
turn grey pins solid.

## The Mumbai collection in the live index (10 December)

`evals.mumbai_eval --export-index` writes the photos of the
leave-one-photographer-out gallery to `index_extra.npz`, with their vectors
from the live model. Those are Commons category photos that show a place, and
street and search photos that keypoints verified, but not photos filed under
two spots. `make bundle-release` appends them, keeping only catalogue places
and never a Commons photo twice. The vectors match the production embeddings
exactly (cosine 1.0 on 1,563 shared photos).

| | Live (`…20261209-all`) | With Mumbai (`…20261210-mumbai-all`) |
|---|---|---|
| Photos indexed | 8,616 | 10,242 (+1,626) |
| Mumbai spots with 10+ photos | 67 | 85 |
| Mumbai spots with 5–9 / under 5 / none | 63 / 67 / 3 | 46 / 67 / 2 |
| Smoke gate (60 photos), Recall@5 / Recall@1 | 73.3% / 60.0% | 73.3% / 60.0% |

**Regression check on the global test set.** The evaluation index was
compared with and without the extra photos. Extra photos were left out when
they were the test's own query photos, near-copies of them, or photos of its
held-out "unknown" places. Recall@1 went 40.1% → 40.5%, Mumbai queries 45.7%
→ 47.9%, and AUROC for unknown places 0.631 → 0.637. Paired, 1 photo is
newly wrong and 3 are newly right. Nothing got worse.

31 spots with verified photos aren't in the catalogue yet, so their photos
stay out. The 67 thin spots stay thin; the self-labelling loop is what can
fill them.
