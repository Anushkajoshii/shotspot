"""Embed every photo in the splits file with one model.

Run it:  uv run python -m ml.embed --model dinov2-small
Output:  models/<model>/embeddings.npy and photo_ids.npy (same row order)
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from data_pipeline.config import ROOT
from ml.datasets import SPLITS_CSV, read_splits
from ml.embedders import load_embedder

log = logging.getLogger(__name__)
MODELS_DIR = ROOT / "models"


def run(model_name: str, splits_csv: Path = SPLITS_CSV, batch_size: int = 32) -> Path:
    rows = read_splits(splits_csv)
    embedder = load_embedder(model_name)
    out_dir = MODELS_DIR / model_name
    out_dir.mkdir(parents=True, exist_ok=True)

    paths = [ROOT / r.path for r in rows]
    log.info(
        "Embedding %d photos with %s on %s",
        len(paths),
        model_name,
        getattr(embedder, "device", "?"),
    )
    start = time.perf_counter()
    vectors = embedder.embed_paths(paths, batch_size=batch_size)
    seconds = time.perf_counter() - start

    np.save(out_dir / "embeddings.npy", vectors)
    np.save(out_dir / "photo_ids.npy", np.array([r.photo_id for r in rows], dtype=np.int64))
    (out_dir / "embed_info.json").write_text(
        json.dumps(
            {
                "model": model_name,
                "model_id": getattr(embedder, "model_id", model_name),
                "dim": int(vectors.shape[1]),
                "photos": len(rows),
                "device": getattr(embedder, "device", "?"),
                "seconds": round(seconds, 1),
                "ms_per_image": round(1000 * seconds / max(len(rows), 1), 1),
            },
            indent=2,
        )
    )
    log.info("Done in %.0fs (%.0f ms/image)", seconds, 1000 * seconds / max(len(rows), 1))
    return out_dir


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small")
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print("Saved to", run(args.model, batch_size=args.batch_size))


if __name__ == "__main__":
    main()
