# How ShotSpot is evaluated

The numbers in the README come from this process. It's built so that they can't be accidentally inflated.

## 0. The live protocol: Mumbai test set v1.3

Since ShotSpot became Mumbai only ([ADR-024](adr/0024-mumbai-only.md)), the headline numbers answer one question: *a visitor photographs a Mumbai spot we cover; does ShotSpot name it?* (`make release-eval`, `evals/mumbai_release.py`).

Each release also reports the same test photos with a fixed film look, and a private set of real film frames when one exists, as separate rows; a drop of more than 3 points of Recall@5 in any of them blocks `make promote` and the CI smoke check ([ADR-027](adr/0027-photos-and-film-frames-apart.md)).

- **Queries:** 276 test photos of 52 spots (and separate val photos), frozen as ids in `evals/testset/mumbai-v1.3.json` (v1.2 without its one TMDB still, which the release never read; ADR-026). Commons photos are split by **photographer**, with at most 3 queries per photographer per spot, so one burst of near-identical shots can't count 27 times.
- **Leave one photographer out:** each query is searched against the release index with **every photo by the same photographer and every near-duplicate removed**, so it behaves like a stranger's new photo.
- **Unknowns:** 361 test photos of other cities' places (one per place), which must get "not a known spot".
- **Calibration:** the logistic-regression calibrator and its threshold are fitted on val for 90% right answers; test is read once.
- **Leak caught and closed:** 157 candidate test photos were in the data the live model was trained or chosen on; they're excluded ([ADR-022](adr/0022-one-city-in-depth.md)).
- **Known biases:** queries are photos that keypoints matched to another photographer's photo, so they lean easier than a random upload; unknowns from other cities are easier than an unknown Mumbai street (with held-out Mumbai spots as unknowns, AUROC was 0.94 rather than 0.98); real film frames aren't in the set yet.

Every test photo's outcome is saved to `evals/results/release-<version>-cases.json`, and the [failure gallery](failures.md) is generated from it.

The sections below describe the **model-development protocol** (place-held-out, nine cities), used to choose the model, its training and its calibration method. Its numbers are in [results.md](results.md) as history.

## 1. Split by place, not by photo

If photos of the Gateway of India were in both training and test, the model could "remember" the place instead of recognising it, and the score would look better than it really is. So we split **places**:

| Split | Share of places | Used for |
|---|---|---|
| train | 65% | Fine-tuning the model, and indexed for search |
| val | 15% | Choosing settings and the "not a known spot" threshold |
| test | 15% | The final numbers. Never used to choose anything |
| unknown | 5% | **Never indexed.** Their photos should get "not a known spot" |

Each place's split comes from a hash of its ID, so it's random but always the same, and adding new places never moves old ones.

For val and test places, up to 4 photos per place (never more than half) become **queries**, and the rest go into the index as the **gallery**, so the right answer is always findable. The model has still never been trained on these places.

**Test set v3:** 424 photos of 133 held-out places, plus 248 photos of places not in the database: **672 images** across nine cities. v2 (before Delhi, Agra, Hyderabad, Udaipur and Jodhpur were added and Seoul was retired) had 632; v1 had one photo per place, 326 images. Because splits come from a stable hash, places that were in test before are still in test.

## 2. Close the sneaky leaks

- **Same photo, two places.** Commons sometimes files one photo under two places. We drop those, since there is no single right answer.
- **Near-duplicates.** A query that is almost identical to one of its own gallery photos (the same photo uploaded twice, or a crop) would be too easy. We compare 64-bit perceptual hashes and move those queries into the gallery.
- **Threshold on val only.** The "not a known spot" threshold is chosen on val. Test is only read once, for the report.

`check_no_leakage()` checks all of this every time the splits are made, and the tests check that it catches leaks.

## 3. What we measure

| Metric | Plain meaning |
|---|---|
| **Recall@1** | How often the top answer is the right place |
| **Recall@5** | How often the right place is somewhere in the top 5 |
| **mAP@5** | Rewards having the right place higher up the top 5 |
| **Median distance error** | When the top answer is wrong, how far away (km) it is, on the median |
| **Abstain precision** | Of all "not a known spot" answers, how many were the right call |
| **Unknown caught** | Share of unknown-place photos that got "not a known spot" |
| **Wrong but confident** | Share of answers that were given confidently but were wrong. The number we most want low |
| **AUROC** | How well the confidence score separates known from unknown places (1.0 is perfect, 0.5 is a coin flip) |
| **p50 / p95 latency** | Time to load, embed and search one photo on a CPU, like the free server |
| **95% confidence interval** | The range the number could reasonably fall in by chance, given the test-set size (bootstrap: the test photos are resampled 2,000 times). If two models' intervals overlap a lot, their difference may not be real |
| **Recall@1 by city** | The same metric for each city separately, because ShotSpot is India-first |

Results have three columns:

| Column | What it is |
|---|---|
| **Site photos** | Held-out Commons photos, as they are |
| **Simulated film look** | The same photos given a fixed film treatment ([evals/film_look.py](../evals/film_look.py)): teal-orange or night grade, 2.39:1 letterbox, grain, vignette |
| **Real film frames** | Frames you capture and label yourself ([evals/testset/README.md](../evals/testset/README.md)) |

Film frames are colour-graded and letterboxed, which makes them harder, and closing that gap is the main goal of Part 5. Real frames can't be downloaded (ADR-011) and take time to collect, so the simulated column lets us measure the gap from day one.

**An honest caveat:** the simulated look is a stand-in, not the real thing. Its settings are fixed and kept separate from the random film-style augmentations used in training, but a model trained on film-style augmentations will still find it easier than real frames. So improvements on the simulated column are a good sign, and only the real-frames column is final proof.

**What the baseline showed:** off-the-shelf DINOv2 scored the same on site photos and on their simulated film look, because it is already robust to colour changes. The real gap must come from things a filter can't fake: framing, actors in front of the place and set lighting. So the simulated column mostly guards against regressions, and real frames are needed to measure the true gap.

## 4. How places are ranked

The index returns the 50 nearest reference photos. Each place is scored by its **best** photo, and places are ranked by that score. The same search code runs in the evaluation and in the live API, so the numbers describe what users get.

## 4a. Calibrated "not a known spot"

The search gives three cheap signals: similarity, the **margin** over the second-best place, and how many of the top photo hits belong to the best place. `ml/calibrate.py` turns them into a probability that the answer is right, with a logistic regression fitted on **val**. The threshold is the lowest probability at which val answers are still right at least 80% of the time. On test, answers are right 80.2% of the time, and the calibration error (ECE: the average gap between "said" and "actually right") is 0.046. The report also shows other targets (60–90%), so the trade-off between answering more and being right more is visible.

## 4b. Keypoint re-ranking (measured, not shipped)

`evals/run_rerank.py` checks the top 5 candidates with ALIKED keypoints, LightGlue matching and MAGSAC, and adds a bonus for inliers. The bonus weight is chosen on val. On test set v2 it gained +0.9 points Recall@1 (within the margin) and cost +0.46 s per photo, so it isn't switched on (ADR-017). Run it with `make rerank-eval`.

## 5. Run it

```bash
make baseline                     # splits -> embed -> index -> eval
uv run python -m evals.ablations  # the ablation report: evals/results/ablation.md
```

Results are saved to `evals/results/<model>.json` and `.md`, and logged to MLflow (DagsHub when `MLFLOW_TRACKING_URI` is set, otherwise a local `mlruns/` folder).

## 6. Quality gates

### Smoke eval on every pull request (`evals/smoke.py`)
- **60 photos** from the Mumbai test set, spread over its spots (labels in `evals/smoke/labels.csv`; the photos stay in the private store, `smoke/v3`).
- Scored with the **same code path as the API** (preprocessing, ONNX model, index, calibration), against the bundle named in `api/BUNDLE_VERSION`. So it catches broken code as well as worse models.
- The live index contains every photo, so each smoke photo is searched with **itself, its photographer's other photos and its near-duplicates left out** (the `exclude` column), like the release eval.
- **CI fails if Recall@5 drops more than 3 points** below `evals/smoke/baseline.json`. A PR that changes the model on purpose runs `make smoke-baseline` and commits the new baseline, so the change is visible in review.
- Baseline for the live release: Recall@1 91.7%, Recall@5 96.7%. Smoke numbers are only compared with each other, never reported as the headline.
- CI reads the bundle and photos from the private Hugging Face store with a **read-only** token (`HF_SMOKE_TOKEN`), so it can never deploy. Pull requests from forks get no secrets and skip the check.

### Full eval before promotion (`make promote`, `ml/registry.py`)
Promoting a bundle to production requires its full test-set results:
- Recall@5 no more than 3 points below the current production model;
- right answers within 3 points of the calibration promise;
- and the smoke gate.

Only then is it registered in the **MLflow model registry on DagsHub** (`shotspot-recognition`, with the `production` alias), and `api/BUNDLE_VERSION` is set for a PR. Checked: the off-the-shelf model is refused (Recall@5 43.9% against a floor of 46.9%), the previous model is registered as v1, and the live model as v2.

## 7. Live numbers and failed queries

The test set says how the model *should* do; the upload log says how it
*does*. Every search writes one row to Supabase's `upload_log`: the model
version, the place it answered (or "not a known spot"), its confidence and
latency. Under each result the website asks **"Is this the right place?
👍 / 👎"**, and the answer is stored on that same row (once per result).
No photo, location or IP address is ever kept (ADR-010).

```bash
make live-report                  # last 30 days
make live-report ARGS="--days 7"
```

It writes to `build/live/` (not in git):

| File | What's in it |
|---|---|
| `report.md` | Per model version: searches, answered, "not a known spot", rated, thumbs-up rate, p50/p95 latency |
| `failed_queries.csv` | Every search to look at: thumbs down, "not a known spot", or an answer below 65% confidence |
| `retrain_priorities.csv` | Places ranked by need: thumbs down count twice, low-confidence answers once |

**Retraining loop:** the top places in `retrain_priorities.csv` get more
reference photos first (`make photos`), then the next model goes through the
normal gated release (full eval, smoke gate, `make promote`). Because photos
are never kept, the export can't contain them; it points at *places*, not
pictures.

**Drift report** (`make drift`, and the weekly job's last step,
`evals/drift.py`): compares the last 7 days of real searches with the 4 weeks
before, for the model that answered this week. It flags a drop of 10 points
in the share answered, of 0.10 in the median confidence of answers, or a rise
of 15 points in thumbs down (with 10 or more ratings each week). It needs 20
searches in each window, so a new model or a quiet month says "too few"
rather than guessing. It reports and never fails the job: a flag means look
at `failed_queries.csv`.
