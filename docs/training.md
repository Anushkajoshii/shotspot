# Training

How the off-the-shelf model is fine-tuned to recognise ShotSpot's places, on a laptop or on Kaggle's free GPU.

## The idea in one paragraph

The model turns every photo into a list of 768 numbers (an embedding). Photos of the same place should get similar numbers, and photos of different places different ones. Fine-tuning shows the model batches with several photos of each of a few places, and the loss pulls photos of the same place together and pushes different places apart. The default is **Multi-Similarity loss with hard-pair mining**, which learns most from the pairs the model currently confuses. **ArcFace** is also available (`--loss arcface`). Only the last 4 of DINOv2's 12 layers are trained. With a few thousand photos, retraining everything would just memorise them.

## What keeps the comparison fair

| Kept the same as the baseline | Why |
|---|---|
| DINOv2-small, and the same embedding (CLS + mean of patches) | Only the fine-tuning changes |
| Preprocessing at inference, the FAISS index, `run_eval.py` | The numbers measure the same pipeline users get |
| Place-held-out splits | Training only ever sees **train** places |

After every epoch, Recall@1 is measured on **val** places (never trained on), and the best epoch is kept. **Test** places are used once, by `run_eval.py`, for the final numbers.

## Settings (`ml/train.py`)

| Setting | Default | Meaning |
|---|---|---|
| `--epochs` | 8 | Passes over the training photos |
| `--batch-size` / `--per-place` | 48 / 4 | 12 places × 4 photos in every batch |
| `--unfreeze-blocks` | 4 | How many of the 12 layers are trained |
| `--lr` / `--head-lr` | 2e-5 / 1e-3 | Learning rates for the model and the ArcFace weights |
| `--loss` | `ms` | `ms` (Multi-Similarity + mining) or `arcface` |
| `--augment` | `basic` | `basic`: random crops, slight rotation, colour and blur (no mirroring, since a mirrored building looks like a different place). `film`: the same, plus a random film-style treatment on 60% of photos (below) |

## Film-look augmentations (`--augment film`, ADR-002)

People upload film frames and reel screenshots, not tourist photos. So while training, 60% of photos get a random mix of:

| Effect | Variations |
|---|---|
| Colour grade | teal-orange (random strength and tint), bleach bypass, warm vintage, cool night |
| Frame | cinema letterbox at 1.85, 2.0, 2.35, 2.39 or 2.76, or a vertical 9:16 reel with blurred fill |
| Overlays | subtitle-like white strokes near the bottom |
| Texture | film grain, vignette, soft or motion blur, JPEG re-compression |

This code (`ml/film_augment.py`) is kept separate from the fixed "simulated film look" used for testing (`evals/film_look.py`), and covers many more kinds of change, so the model can't just learn the test. Real film frames remain the final proof.

## On a laptop (Apple GPU or CPU)

```bash
make train                                  # ~7 min per epoch on an M3 (7k photos)
make embed index eval MODEL=<run name>      # test it on held-out places
```

## On Kaggle (free GPU)

1. Open `notebooks/kaggle_finetune.ipynb` on Kaggle (**File → Import notebook**, or upload it).
2. Turn on **GPU** and **Internet**, and add the `DAGSHUB_USER` and `DAGSHUB_TOKEN` secrets. The notebook's first cell explains where.
3. **Run all.** It downloads the data with DVC, trains for 25 epochs, logs every epoch to MLflow on DagsHub, and zips the best model.
4. Download the zip, unzip it into `models/`, and run `make embed index eval MODEL=<run name>`.

The notebook is a thin wrapper: it runs the same `ml/train.py` as the laptop.

## Where results go

- `models/<run>/train_info.json`: settings, val Recall per epoch, and the best epoch.
- MLflow on DagsHub, experiment `shotspot-training`, with every epoch's loss and val Recall.
- `evals/results/<run>.json` and `.md`: the held-out test numbers from `make eval`.
