"""The search index: FAISS HNSW over reference-photo embeddings.

The model and the index that it built are one unit (ADR-006). A bundle folder
holds both the index and a manifest naming the model, so they can't be mixed.

    models/<version>/
        index.faiss      the HNSW graph
        index_ids.json   row -> photo id and place key
        manifest.json    model name, version, counts, build time

Build:  uv run python -m ml.index --model dinov2-small
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ml.datasets import SPLITS_CSV, read_splits

log = logging.getLogger(__name__)

HNSW_M = 32
HNSW_EF_CONSTRUCTION = 200
HNSW_EF_SEARCH = 128


@dataclass
class PlaceHit:
    place_key: str
    score: float  # best cosine similarity among this place's photos
    photo_id: int  # the photo that gave that score
    votes: int = 1  # how many of the photo hits belong to this place


def build_hnsw(vectors: np.ndarray):
    import faiss

    index = faiss.IndexHNSWFlat(vectors.shape[1], HNSW_M, faiss.METRIC_INNER_PRODUCT)
    index.hnsw.efConstruction = HNSW_EF_CONSTRUCTION
    index.add(np.ascontiguousarray(vectors, dtype=np.float32))
    index.hnsw.efSearch = HNSW_EF_SEARCH
    return index


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


class Index:
    """Search reference photos, then turn photo hits into a ranking of places."""

    def __init__(
        self,
        faiss_index,
        photo_ids: Sequence[int],
        place_keys: Sequence[str],
        manifest: dict | None = None,
    ):
        self.faiss_index = faiss_index
        self.photo_ids = list(photo_ids)
        self.place_keys = list(place_keys)
        self.manifest = manifest or {}

    @property
    def size(self) -> int:
        return len(self.photo_ids)

    @property
    def n_places(self) -> int:
        return len(set(self.place_keys))

    def search(
        self,
        queries: np.ndarray,
        k_photos: int = 50,
        allowed_places: set[str] | None = None,
        exclude_photo_ids: set[int] | None = None,
    ) -> list[list[PlaceHit]]:
        """For each query, places ranked by their best-matching photo.

        allowed_places limits the answer to those places (used when GPS
        narrows the search, ADR-005). We then search deeper so enough
        allowed photos come back.

        exclude_photo_ids leaves those photos out ("leave-one-out"), so a
        photo that is itself in the index can be scored fairly (CI smoke eval).
        """
        deep = allowed_places is not None or bool(exclude_photo_ids)
        k = min(self.size, max(k_photos * 10, 500) if deep else k_photos)
        scores, rows = self.faiss_index.search(np.ascontiguousarray(queries, np.float32), k)
        results = []
        for s_row, r_row in zip(scores, rows, strict=True):
            best: dict[str, PlaceHit] = {}
            seen = 0
            for score, row in zip(s_row, r_row, strict=True):
                if row < 0 or seen >= k_photos:
                    continue
                if exclude_photo_ids and self.photo_ids[row] in exclude_photo_ids:
                    continue
                key = self.place_keys[row]
                if allowed_places is not None and key not in allowed_places:
                    continue
                seen += 1
                if key not in best:
                    best[key] = PlaceHit(key, float(score), self.photo_ids[row])
                else:
                    best[key].votes += 1
                    if score > best[key].score:
                        best[key].score, best[key].photo_id = float(score), self.photo_ids[row]
            results.append(sorted(best.values(), key=lambda h: -h.score))
        return results

    def save(self, folder: Path) -> None:
        import faiss

        folder.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.faiss_index, str(folder / "index.faiss"))
        (folder / "index_ids.json").write_text(
            json.dumps({"photo_ids": self.photo_ids, "place_keys": self.place_keys})
        )
        (folder / "manifest.json").write_text(json.dumps(self.manifest, indent=2))

    @classmethod
    def load(cls, folder: Path) -> Index:
        import faiss

        ids = json.loads((folder / "index_ids.json").read_text())
        manifest = json.loads((folder / "manifest.json").read_text())
        index = faiss.read_index(str(folder / "index.faiss"))
        index.hnsw.efSearch = HNSW_EF_SEARCH
        return cls(index, ids["photo_ids"], ids["place_keys"], manifest)


def build_from_embeddings(
    model_dir: Path,
    splits_csv: Path = SPLITS_CSV,
    version: str | None = None,
    all_photos: bool = False,
) -> Index:
    """The search index.

    Default (for evaluation): photos with role train or gallery; test queries
    and unknown places stay out, so the scores are honest.
    all_photos=True (for production): every photo of every place. Held-out
    photos only exist to measure the model; users should get them all.
    """
    rows = read_splits(splits_csv)
    vectors = np.load(model_dir / "embeddings.npy")
    photo_ids = np.load(model_dir / "photo_ids.npy").tolist()
    row_of = {pid: i for i, pid in enumerate(photo_ids)}
    roles = ("train", "gallery", "query") if all_photos else ("train", "gallery")
    indexed = [r for r in rows if r.role in roles and r.photo_id in row_of]
    matrix = vectors[[row_of[r.photo_id] for r in indexed]]
    info = json.loads((model_dir / "embed_info.json").read_text())
    manifest = {
        "version": version or f"{info['model']}-{datetime.now(UTC):%Y%m%d}",
        "model": info["model"],
        "model_id": info.get("model_id"),
        "dim": int(matrix.shape[1]),
        "photos_indexed": len(indexed),
        "places_indexed": len({r.place_key for r in indexed}),
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "hnsw": {"M": HNSW_M, "efConstruction": HNSW_EF_CONSTRUCTION, "efSearch": HNSW_EF_SEARCH},
    }
    return Index(
        build_hnsw(matrix), [r.photo_id for r in indexed], [r.place_key for r in indexed], manifest
    )


def main(argv: Sequence[str] | None = None) -> None:
    from ml.embed import MODELS_DIR

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    model_dir = MODELS_DIR / args.model
    index = build_from_embeddings(model_dir)
    index.save(model_dir)
    print(f"Indexed {index.size} photos of {index.n_places} places -> {model_dir}")


if __name__ == "__main__":
    main()
