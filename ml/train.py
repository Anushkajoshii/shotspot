"""Fine-tune the embedding model with metric learning (Multi-Similarity or ArcFace).

The idea: photos of the same place should land close together, photos of
different places far apart. Each batch holds several photos of each of a
handful of places (an "M per class" sampler), and ArcFace pushes each
photo's embedding towards its own place and away from the others.

What stays the same as the baseline, so the comparison is fair:
  * DINOv2-small, and the same 768-number embedding (CLS + mean of patches)
  * the same preprocessing at inference, the same index, the same eval

Only places in the TRAIN split are used for training. After every epoch we
measure Recall@1 on the VAL places (never seen in training) and keep the
best epoch. TEST places are never touched here.

Run it:
    uv run --group ml python -m ml.train --epochs 8            # Apple GPU / CPU
    python -m ml.train --epochs 25 --device cuda               # Kaggle GPU

Output: models/<run-name>/hf/ (weights) and train_info.json.
Then: make embed index eval MODEL=<run-name>
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import random
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from data_pipeline.config import ROOT
from ml.augment import AUGMENTS, train_tensor
from ml.datasets import SPLITS_CSV, Row, read_splits
from ml.embedders import resolve_model

log = logging.getLogger(__name__)
MODELS_DIR = ROOT / "models"


@dataclass
class TrainConfig:
    base: str = "dinov2-small"
    epochs: int = 8
    batch_size: int = 48
    per_place: int = 4  # photos of each place in a batch
    unfreeze_blocks: int = 4  # train only the last N transformer blocks
    lr: float = 2e-5  # backbone
    head_lr: float = 1e-3  # ArcFace class weights
    weight_decay: float = 0.05
    warmup_epochs: float = 0.5
    loss: str = "ms"  # "ms" = Multi-Similarity + hard-pair mining, or "arcface"
    ms_alpha: float = 2.0
    ms_beta: float = 50.0
    ms_base: float = 0.5
    miner_epsilon: float = 0.1
    arcface_margin: float = 28.6  # degrees
    arcface_scale: float = 64.0
    augment: str = "basic"
    min_photos_per_place: int = 2
    # "gldv2" adds Google Landmarks v2 landmarks as extra train-only classes
    # (ml/external.py; landmarks that are our places are left out).
    extra: str = ""
    extra_max_photos: int = 40_000
    # A different splits CSV (e.g. the Mumbai one from evals.mumbai_eval).
    splits: str = ""
    # Look-alike batches: each batch holds a seed place plus its N nearest
    # places by centroid (re-mined every epoch). 0 = the plain M-per-class sampler.
    hard_negatives: int = 0
    # With hard negatives: share of seed places drawn from <splits>.focus.json.
    focus_share: float = 0.75
    workers: int = 4
    seed: int = 7
    device: str = "auto"
    name: str = ""


# ---- data ------------------------------------------------------------------


def training_rows(rows: Sequence[Row], min_photos: int) -> tuple[list[Row], dict[str, int]]:
    """Train-split photos of places with enough photos to form positive pairs."""
    train = [r for r in rows if r.split == "train" and r.role == "train"]
    counts = Counter(r.place_key for r in train)
    keep = sorted(k for k, n in counts.items() if n >= min_photos)
    label_of = {k: i for i, k in enumerate(keep)}
    return [r for r in train if r.place_key in label_of], label_of


class PlacePhotos:
    """Training photos and their place labels (a torch Dataset).

    Defined at module level so DataLoader workers can be started on macOS
    (which spawns workers and must pickle the dataset).
    """

    def __init__(self, rows: Sequence[Row], label_of: dict[str, int], augment_name: str, seed: int):
        self.rows = list(rows)
        self.labels = [label_of[r.place_key] for r in self.rows]
        self.augment_name = augment_name
        self.seed = seed

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, i: int):
        import torch
        from PIL import Image

        # DataLoader gives each worker a fresh seed every epoch, so every
        # epoch sees different crops while runs stay reproducible.
        rng = np.random.default_rng([torch.initial_seed() % 2**32, self.seed, i])
        with Image.open(ROOT / self.rows[i].path) as im:
            x = train_tensor(im, AUGMENTS[self.augment_name], rng)
        return torch.from_numpy(x), self.labels[i]


class ConfusableBatches:
    """Batches of look-alike places, so the loss has to tell them apart.

    Each batch: a seed place, its `neighbours` nearest places (by centroid of
    their photos under the current model), then random places to fill it, with
    `per_place` photos each. Seeds come from `focus` places `focus_share` of the
    time. Without neighbours yet (before the first mining) batches are random.
    """

    def __init__(
        self,
        labels: Sequence[int],
        per_place: int,
        batch_size: int,
        neighbours: int,
        focus: set[int] | None = None,
        focus_share: float = 0.75,
        seed: int = 7,
    ):
        self.by_label: dict[int, list[int]] = {}
        for i, lab in enumerate(labels):
            self.by_label.setdefault(lab, []).append(i)
        self.labels = sorted(self.by_label)
        self.focus = sorted(focus or set())
        self.focus_share = focus_share
        self.per_place = per_place
        self.places_per_batch = batch_size // per_place
        self.neighbours = neighbours
        self.n_batches = max(1, len(labels) // batch_size)
        self.near: dict[int, list[int]] = {}
        self.rng = np.random.default_rng(seed)

    def set_neighbours(self, centroids: np.ndarray, labels: Sequence[int]) -> None:
        sims = centroids @ centroids.T
        np.fill_diagonal(sims, -np.inf)
        order = np.argsort(-sims, axis=1)[:, : self.neighbours]
        self.near = {labels[i]: [labels[j] for j in row] for i, row in enumerate(order)}

    def batch_places(self) -> list[int]:
        pool = self.focus if self.focus and self.rng.random() < self.focus_share else self.labels
        seed = int(self.rng.choice(pool))
        chosen = [seed]
        for lab in self.near.get(seed, []):
            if lab not in chosen and len(chosen) < self.places_per_batch:
                chosen.append(lab)
        while len(chosen) < self.places_per_batch:
            lab = int(self.rng.choice(self.labels))
            if lab not in chosen:
                chosen.append(lab)
        return chosen

    def __iter__(self):
        for _ in range(self.n_batches):
            batch = []
            for lab in self.batch_places():
                photos = self.by_label[lab]
                replace = len(photos) < self.per_place
                batch += [int(i) for i in self.rng.choice(photos, self.per_place, replace=replace)]
            yield batch

    def __len__(self) -> int:
        return self.n_batches


def centroids(emb: np.ndarray, labels: Sequence[int]) -> tuple[np.ndarray, list[int]]:
    """Mean embedding per label, L2-normalised."""
    labs = sorted(set(labels))
    pos = {lab: k for k, lab in enumerate(labs)}
    c = np.zeros((len(labs), emb.shape[1]), np.float32)
    for e, lab in zip(emb, labels, strict=True):
        c[pos[lab]] += e
    c /= np.clip(np.linalg.norm(c, axis=1, keepdims=True), 1e-12, None)
    return c, labs


def with_gldv2(rows: list[Row], max_photos: int, seed: int) -> tuple[list[Row], dict[str, int]]:
    """Our rows plus GLDv2 train rows, minus anything that is one of our places."""
    from data_pipeline.config import PROCESSED_DIR
    from data_pipeline.io import read_jsonl
    from ml.datasets import dhash
    from ml.external import gldv2_rows

    places = list(read_jsonl(PROCESSED_DIR / "places_merged.jsonl"))
    # Near-duplicate check against the photos we evaluate on (not train ones).
    held_out = [dhash(ROOT / r.path) for r in rows if r.split != "train"]
    extra, report = gldv2_rows(places, max_photos=max_photos, our_hashes=held_out, seed=seed)
    return [*rows, *extra], report


# ---- model -----------------------------------------------------------------


def pick_device(name: str) -> str:
    import torch

    if name != "auto":
        return name
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def build_model(base: str, unfreeze_blocks: int):
    import torch
    from transformers import AutoModel

    backbone = AutoModel.from_pretrained(resolve_model(base))
    for p in backbone.parameters():
        p.requires_grad = False
    blocks = backbone.encoder.layer
    for block in blocks[len(blocks) - unfreeze_blocks :]:
        for p in block.parameters():
            p.requires_grad = True
    for p in backbone.layernorm.parameters():
        p.requires_grad = True

    class Embedder(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.backbone = m

        def forward(self, x):
            tokens = self.backbone(pixel_values=x).last_hidden_state
            feats = torch.cat([tokens[:, 0], tokens[:, 1:].mean(dim=1)], dim=1)
            return torch.nn.functional.normalize(feats, dim=1)

    return Embedder(backbone)


def lr_at(step: int, total: int, warmup: int) -> float:
    """Linear warm-up, then cosine decay to 5% of the peak."""
    if step < warmup:
        return (step + 1) / max(1, warmup)
    progress = (step - warmup) / max(1, total - warmup)
    return 0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * min(1.0, progress)))


# ---- validation --------------------------------------------------------------


def embed_paths(model, paths: Sequence[Path], device: str, batch: int = 64) -> np.ndarray:
    import torch
    from PIL import Image

    from ml.preprocess import batch as to_batch

    out = []
    model.eval()
    with torch.inference_mode():
        for i in range(0, len(paths), batch):
            imgs = []
            for p in paths[i : i + batch]:
                with Image.open(p) as im:
                    imgs.append(im.convert("RGB"))
            x = torch.from_numpy(to_batch(imgs)).to(device)
            out.append(model(x).float().cpu().numpy())
    model.train()
    return np.concatenate(out) if out else np.zeros((0, 0), np.float32)


def validate(model, rows: Sequence[Row], device: str, keep: dict | None = None) -> dict[str, float]:
    """Recall@1/5 for VAL queries against train photos + val gallery.

    Plain NumPy search (exact, and keeps FAISS out of the PyTorch process).
    """
    index_rows = [
        r
        for r in rows
        if (r.split == "train" and r.role == "train") or (r.split == "val" and r.role == "gallery")
    ]
    queries = [r for r in rows if r.split == "val" and r.role == "query"]
    gallery = embed_paths(model, [ROOT / r.path for r in index_rows], device)
    q = embed_paths(model, [ROOT / r.path for r in queries], device)
    if keep is not None:  # reused to mine look-alike places for the next epoch
        keep["paths"] = [r.path for r in index_rows]
        keep["emb"] = gallery
    sims = q @ gallery.T
    keys = np.array([r.place_key for r in index_rows])
    r1 = r5 = 0
    for i, row in enumerate(queries):
        ranked: list[str] = []
        for j in np.argsort(-sims[i]):
            if keys[j] not in ranked:
                ranked.append(keys[j])
            if len(ranked) == 5:
                break
        r1 += ranked[0] == row.place_key
        r5 += row.place_key in ranked
    n = max(1, len(queries))
    return {"val_recall_at_1": r1 / n, "val_recall_at_5": r5 / n, "val_queries": len(queries)}


# ---- training loop -------------------------------------------------------------


def train(cfg: TrainConfig, splits_csv: Path = SPLITS_CSV) -> Path:
    import torch
    from pytorch_metric_learning import losses, miners, samplers

    random.seed(cfg.seed)
    np.random.seed(cfg.seed)
    torch.manual_seed(cfg.seed)
    device = pick_device(cfg.device)
    name = cfg.name or f"{cfg.base}-ft-{datetime.now(UTC):%Y%m%d-%H%M}"
    out_dir = MODELS_DIR / name
    out_dir.mkdir(parents=True, exist_ok=True)

    if cfg.splits:
        splits_csv = Path(cfg.splits)
    rows = read_splits(splits_csv)
    extra_report: dict[str, int] = {}
    if cfg.extra == "gldv2":
        rows, extra_report = with_gldv2(rows, cfg.extra_max_photos, cfg.seed)
        log.info("Google Landmarks v2: %s", extra_report)
    elif cfg.extra:
        raise ValueError(f"Unknown extra data: {cfg.extra}")
    train_rows, label_of = training_rows(rows, cfg.min_photos_per_place)
    log.info(
        "Training on %d photos of %d places, device %s", len(train_rows), len(label_of), device
    )

    dataset = PlacePhotos(train_rows, label_of, cfg.augment, cfg.seed)
    confusable = None
    if cfg.hard_negatives:
        focus_file = splits_csv.with_suffix(".focus.json")
        focus_keys = set(json.loads(focus_file.read_text())) if focus_file.exists() else set()
        confusable = ConfusableBatches(
            dataset.labels,
            cfg.per_place,
            cfg.batch_size,
            cfg.hard_negatives,
            focus={label_of[k] for k in focus_keys if k in label_of},
            focus_share=cfg.focus_share,
            seed=cfg.seed,
        )
        loader = torch.utils.data.DataLoader(
            dataset,
            batch_sampler=confusable,
            num_workers=cfg.workers,
            persistent_workers=cfg.workers > 0,
            pin_memory=device == "cuda",
        )
    else:
        sampler = samplers.MPerClassSampler(
            dataset.labels,
            m=cfg.per_place,
            batch_size=cfg.batch_size,
            length_before_new_iter=len(dataset),
        )
        loader = torch.utils.data.DataLoader(
            dataset,
            batch_size=cfg.batch_size,
            sampler=sampler,
            num_workers=cfg.workers,
            drop_last=True,
            persistent_workers=cfg.workers > 0,
            pin_memory=device == "cuda",
        )
    row_label = {r.path: label_of[r.place_key] for r in train_rows}

    def mine(keep: dict) -> None:
        """Re-find each place's look-alikes with the model as it is now."""
        if confusable is None:
            return
        pairs = [
            (e, row_label[p])
            for e, p in zip(keep["emb"], keep["paths"], strict=True)
            if p in row_label
        ]
        c, labs = centroids(np.stack([e for e, _ in pairs]), [lab for _, lab in pairs])
        confusable.set_neighbours(c, labs)

    model = build_model(cfg.base, cfg.unfreeze_blocks).to(device)
    dim = model.backbone.config.hidden_size * 2  # CLS + mean of patches
    miner = None
    if cfg.loss == "arcface":
        loss_fn = losses.ArcFaceLoss(
            num_classes=len(label_of),
            embedding_size=dim,
            margin=cfg.arcface_margin,
            scale=cfg.arcface_scale,
        ).to(device)
    elif cfg.loss == "ms":
        # Learns from the most confusing pairs in each batch; suits datasets
        # where each place has only a handful of photos.
        loss_fn = losses.MultiSimilarityLoss(alpha=cfg.ms_alpha, beta=cfg.ms_beta, base=cfg.ms_base)
        miner = miners.MultiSimilarityMiner(epsilon=cfg.miner_epsilon)
    else:
        raise ValueError(f"Unknown loss '{cfg.loss}'")
    groups = [{"params": [p for p in model.parameters() if p.requires_grad], "lr": cfg.lr}]
    if list(loss_fn.parameters()):
        groups.append({"params": list(loss_fn.parameters()), "lr": cfg.head_lr})
    optimizer = torch.optim.AdamW(groups, weight_decay=cfg.weight_decay)
    peaks = [g["lr"] for g in optimizer.param_groups]
    steps_per_epoch = max(1, len(loader))
    total, warmup = cfg.epochs * steps_per_epoch, int(cfg.warmup_epochs * steps_per_epoch)
    use_amp = device == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    tracker = _Tracker(name, cfg)
    history = []
    keep: dict = {}
    best = validate(model, rows, device, keep)
    mine(keep)
    best.update(epoch=0, loss=float("nan"))
    history.append(best)
    tracker.log(best, step=0)
    log.info(
        "Before fine-tuning: val R@1 %.3f  R@5 %.3f",
        best["val_recall_at_1"],
        best["val_recall_at_5"],
    )
    model.backbone.save_pretrained(out_dir / "hf")

    step = 0
    for epoch in range(1, cfg.epochs + 1):
        t0, losses_seen = time.perf_counter(), []
        for x, y in loader:
            scale = lr_at(step, total, warmup)
            for g, peak in zip(optimizer.param_groups, peaks, strict=True):
                g["lr"] = peak * scale
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            with torch.autocast("cuda", dtype=torch.float16, enabled=use_amp):
                emb = model(x)
                loss = loss_fn(emb, y, miner(emb, y)) if miner else loss_fn(emb, y)
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            losses_seen.append(loss.item())
            step += 1
        metrics = validate(model, rows, device, keep)
        mine(keep)
        metrics.update(
            epoch=epoch, loss=float(np.mean(losses_seen)), epoch_seconds=time.perf_counter() - t0
        )
        history.append(metrics)
        tracker.log(metrics, step=epoch)
        improved = metrics["val_recall_at_1"] > best["val_recall_at_1"] or (
            metrics["val_recall_at_1"] == best["val_recall_at_1"]
            and metrics["val_recall_at_5"] > best["val_recall_at_5"]
        )
        log.info(
            "Epoch %d/%d  loss %.3f  val R@1 %.3f  R@5 %.3f  (%.0fs)%s",
            epoch,
            cfg.epochs,
            metrics["loss"],
            metrics["val_recall_at_1"],
            metrics["val_recall_at_5"],
            metrics["epoch_seconds"],
            "  ← best" if improved else "",
        )
        if improved:
            best = metrics
            model.backbone.save_pretrained(out_dir / "hf")

    info = {
        "name": name,
        "config": asdict(cfg),
        "device": device,
        "train_photos": len(train_rows),
        "train_places": len(label_of),
        "extra_data": extra_report,
        "best": best,
        "history": history,
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (out_dir / "train_info.json").write_text(json.dumps(info, indent=2) + "\n")
    tracker.finish(info)
    return out_dir


class _Tracker:
    """MLflow logging when available (DagsHub if MLFLOW_TRACKING_URI is set)."""

    def __init__(self, name: str, cfg: TrainConfig):
        self.run = None
        uri = os.environ.get("MLFLOW_TRACKING_URI")
        if not uri:
            log.info("MLFLOW_TRACKING_URI not set: results go to train_info.json only")
            return
        try:
            import mlflow
        except ImportError:
            return
        self.mlflow = mlflow
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("shotspot-training")
        self.run = mlflow.start_run(run_name=name)
        mlflow.log_params(asdict(cfg))

    def log(self, metrics: dict, step: int) -> None:
        if self.run:
            self.mlflow.log_metrics(
                {
                    k: float(v)
                    for k, v in metrics.items()
                    if isinstance(v, int | float) and not math.isnan(v)
                },
                step=step,
            )

    def finish(self, info: dict) -> None:
        if self.run:
            self.mlflow.log_dict(info, "train_info.json")
            self.mlflow.end_run()


def main(argv: Sequence[str] | None = None) -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for field, default in asdict(TrainConfig()).items():
        parser.add_argument(f"--{field.replace('_', '-')}", type=type(default), default=default)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    out = train(TrainConfig(**vars(args)))
    print("Saved fine-tuned model to", out)


if __name__ == "__main__":
    main()
