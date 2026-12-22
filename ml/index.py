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

# Commons photos taken out of the search, in released bundles too, so a bad
# reference photo is gone with a deploy and not only with the next model.
# 53830476: "World One.png", a cut-out on a transparent background. Its hidden
# pixels are black, so to the model it was a black picture, and every blank
# photo matched it ("Lodha World One, 99%").
RETIRED_PHOTO_IDS = frozenset({53830476})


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
        photo_ids: Sequence[int | str],
        place_keys: Sequence[str],
        manifest: dict | None = None,
    ):
        self.faiss_index = faiss_index
        self.photo_ids = list(photo_ids)
        self.place_keys = list(place_keys)
        self.manifest = manifest or {}
        self._retired = {i for i, p in enumerate(self.photo_ids) if p in RETIRED_PHOTO_IDS}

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
        # Retired photos are skipped below; ask for as many more in their place.
        k = min(self.size, max(k_photos * 10, 500) if deep else k_photos + len(self._retired))
        scores, rows = self.faiss_index.search(np.ascontiguousarray(queries, np.float32), k)
        results = []
        for s_row, r_row in zip(scores, rows, strict=True):
            best: dict[str, PlaceHit] = {}
            seen = 0
            for score, row in zip(s_row, r_row, strict=True):
                if row < 0 or seen >= k_photos or int(row) in self._retired:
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
    extra: Path | Sequence[Path] | None = None,
    allowed_places: set[str] | None = None,
    exclude: frozenset[int] = frozenset(),
) -> Index:
    """The search index.

    Default (for evaluation): photos with role train or gallery; test queries
    and unknown places stay out, so the scores are honest.
    all_photos=True (for production): every photo of every place. Held-out
    photos only exist to measure the model; users should get them all.
    extra: more photos with their vectors (an .npz of photo_ids, place_keys,
    vectors from the same model), such as the verified Mumbai collection.
    allowed_places (the catalogue) limits every photo, base or extra, to
    those places, and a Commons
    photo already indexed ("c123" for 123) is not added twice. Several
    files may be given: the Mumbai collection, then self-labelled visitor
    photos (ml/self_label.py, ids "k..."). Commons photos in `exclude` (the
    home page's sample photos) are never indexed, base or extra.
    """
    exclude = exclude | RETIRED_PHOTO_IDS
    rows = read_splits(splits_csv)
    vectors = np.load(model_dir / "embeddings.npy")
    photo_ids = np.load(model_dir / "photo_ids.npy").tolist()
    row_of = {pid: i for i, pid in enumerate(photo_ids)}
    roles = ("train", "gallery", "query") if all_photos else ("train", "gallery")
    indexed = [
        r
        for r in rows
        if r.role in roles
        and r.photo_id in row_of
        and (allowed_places is None or r.place_key in allowed_places)
        and r.photo_id not in exclude
    ]
    matrix = vectors[[row_of[r.photo_id] for r in indexed]]
    ids: list[int | str] = [r.photo_id for r in indexed]
    keys = [r.place_key for r in indexed]
    extras = [] if extra is None else [extra] if isinstance(extra, Path) else list(extra)
    for path in extras:
        matrix, ids, keys = _add_extra(matrix, ids, keys, path, allowed_places, exclude)
    info = json.loads((model_dir / "embed_info.json").read_text())
    manifest = {
        "version": version or f"{info['model']}-{datetime.now(UTC):%Y%m%d}",
        "model": info["model"],
        "model_id": info.get("model_id"),
        "dim": int(matrix.shape[1]),
        "photos_indexed": len(ids),
        "places_indexed": len(set(keys)),
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "hnsw": {"M": HNSW_M, "efConstruction": HNSW_EF_CONSTRUCTION, "efSearch": HNSW_EF_SEARCH},
    }
    if extras:
        manifest["extra_photos"] = len(ids) - len(indexed)
        manifest["self_labelled_photos"] = sum(str(i).startswith("k") for i in ids)
    return Index(build_hnsw(matrix), ids, keys, manifest)


def _add_extra(
    matrix, ids, keys, extra: Path, allowed_places: set[str] | None, exclude=frozenset()
):
    data = np.load(extra)
    have = {str(i) for i in ids}
    if not len(data["photo_ids"]):
        return matrix, ids, keys
    add = [
        j
        for j, (pid, key) in enumerate(zip(data["photo_ids"], data["place_keys"], strict=True))
        if (allowed_places is None or str(key) in allowed_places)
        and not (pid.startswith("c") and pid[1:] in have)
        and not (pid.startswith("c") and pid[1:].isdigit() and int(pid[1:]) in exclude)
    ]
    if data["vectors"].shape[1] != matrix.shape[1]:
        raise ValueError(
            f"{extra}: vectors are {data['vectors'].shape[1]}-d, the index {matrix.shape[1]}-d"
        )
    vecs = data["vectors"][add].astype(matrix.dtype)
    new_ids = [int(p[1:]) if p.startswith("c") else str(p) for p in data["photo_ids"][add].tolist()]
    return (
        np.vstack([matrix, vecs]),
        [*ids, *new_ids],
        [*keys, *data["place_keys"][add].tolist()],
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
