"""Pack everything the API needs into one versioned folder (ADR-006).

    bundles/<version>/
        model.onnx        the embedding model
        index.faiss       reference-photo index built by that model
        index_ids.json    index row -> photo id and place
        catalog.json      places, their productions and a credited photo each
        manifest.json     versions, threshold, eval summary, file checksums

The model and its index can never be mixed up: they travel together, and the
API checks the checksums before it starts.

Run it:  uv run python -m ml.bundle --model dinov2-small
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from data_pipeline.config import PROCESSED_DIR, ROOT
from data_pipeline.io import read_jsonl

BUNDLES_DIR = ROOT / "bundles"
ARTICLE_DIRS = (
    "extract",
    "place_films",
    "place_films_hi",
    "place_films_mr",
    "place_films_gu",
)  # as load.py
MAX_PRODUCTIONS_PER_PLACE = 25
BUNDLE_FILES = ("model.onnx", "index.faiss", "index_ids.json")
KEPT_EXTRA = ROOT / "data" / "kept" / "index_extra.npz"  # ml/self_label.py


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def place_key(p: dict) -> str:
    return p["wikidata_qid"] or f"{p['name'].lower()}@{p['lat']:.4f},{p['lon']:.4f}"


def build_catalog() -> dict:
    places = {place_key(p): p for p in read_jsonl(PROCESSED_DIR / "places_merged.jsonl")}

    # Films at each place: Wikidata's filming locations, plus the spots read
    # from Wikipedia articles (extract.py, place_films.py). Without the
    # articles, places like the Gateway of India listed no films at all.
    wd = PROCESSED_DIR / "wikidata"
    sources = [wd, *(PROCESSED_DIR / d for d in ARTICLE_DIRS)]
    productions: dict[str, dict] = {}
    for d in sources:
        for p in read_jsonl(d / "productions.jsonl") if (d / "productions.jsonl").exists() else []:
            if p.get("wikidata_qid"):
                productions.setdefault(p["wikidata_qid"], p)
    by_place: dict[str, list[dict]] = defaultdict(list)
    seen: set[tuple[str, str]] = set()
    for d in sources:
        for s in read_jsonl(d / "shots.jsonl") if (d / "shots.jsonl").exists() else []:
            prod = productions.get(s["production_qid"])
            pair = (s["place_key"], s["production_qid"])
            if not prod or s["place_key"] not in places or pair in seen:
                continue
            if s.get("status", "live") != "live":
                continue
            seen.add(pair)
            by_place[s["place_key"]].append(
                {
                    "title": prod["title"],
                    "type": prod["type"],
                    "year": prod["year"],
                    "wikidata_qid": prod["wikidata_qid"],
                    "imdb_id": prod.get("imdb_id"),
                }
            )

    # One credited photo per place, for the result card.
    photo_of: dict[str, dict] = {}
    # The Mumbai collection's Commons photos too (ADR-022), for spots only it has.
    for photos in (PROCESSED_DIR / "photos.jsonl", PROCESSED_DIR / "mumbai" / "photos.jsonl"):
        if not photos.exists():
            continue
        for ph in read_jsonl(photos):
            photo_of.setdefault(
                ph["place_key"],
                {
                    "url": ph["url"],
                    "author": ph["author"],
                    "licence": ph["licence"],
                    "licence_url": ph.get("licence_url"),
                    "source_url": "https://commons.wikimedia.org/wiki/File:"
                    + ph["file_name"].replace(" ", "_"),
                },
            )

    catalog = {}
    for key, p in places.items():
        prods = sorted(by_place.get(key, []), key=lambda x: -(x["year"] or 0))
        catalog[key] = {
            "name": p["name"],
            "city": p["city"],
            "country": p["country"],
            "lat": p["lat"],
            "lon": p["lon"],
            "precision": p["precision"],
            "wikidata_qid": p["wikidata_qid"],
            "source": p["source"],
            "source_url": p.get("source_url"),
            "photo": photo_of.get(key),
            "productions": prods[:MAX_PRODUCTIONS_PER_PLACE],
            "productions_total": len(prods),
        }
    return catalog


LIVE_EXTRA_MODEL = "dinov2-small-ft-people"  # made index_extra.npz before files named a model


def mumbai_extra(model_name: str) -> Path:
    """The verified Mumbai photos' vectors for this model (evals.mumbai_eval
    --export-index --model). Vectors from another model would sit in a
    different space and silently spoil the index, so that is refused."""
    import numpy as np

    mumbai = PROCESSED_DIR / "mumbai"
    own = mumbai / f"index_extra-{model_name}.npz"
    path = own if own.exists() else mumbai / "index_extra.npz"
    if path.exists():
        with np.load(path) as z:
            made_by = str(z["model"]) if "model" in z.files else LIVE_EXTRA_MODEL
        if made_by != model_name:
            raise SystemExit(
                f"{path.name} holds {made_by} vectors, not {model_name}'s. Run: uv run "
                f"--group ml python -m evals.mumbai_eval --export-index --model {model_name}"
            )
    return path


def build(model_name: str, version: str | None = None, all_photos: bool = False) -> Path:
    """Pack a bundle. all_photos=True indexes every photo (for production):
    the evaluation index holds test photos back only to measure honestly."""
    model_dir = ROOT / "models" / model_name
    manifest = json.loads((model_dir / "manifest.json").read_text())
    version = version or manifest["version"] + ("-all" if all_photos else "")
    out = BUNDLES_DIR / version
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(model_dir / "model.onnx", out / "model.onnx")
    catalog = build_catalog()
    if all_photos:
        from data_pipeline.commons import SAMPLE_IDS
        from ml.index import build_from_embeddings

        # The verified Mumbai collection (ADR-022) and self-labelled visitor
        # photos (ADR-023, ml/self_label.py), when they have been exported.
        extras = [p for p in (mumbai_extra(model_name), KEPT_EXTRA) if p.exists()]
        index = build_from_embeddings(
            model_dir,
            version=version,
            all_photos=True,
            extra=extras or None,
            allowed_places=set(catalog),
            exclude=SAMPLE_IDS,  # the home page's samples stay unseen
        )
        index.save(out)
        keys = ("photos_indexed", "places_indexed", "extra_photos", "self_labelled_photos")
        manifest.update({k: index.manifest[k] for k in keys if k in index.manifest})
        manifest["index"] = "all photos (production)"
    else:
        for name in ("index.faiss", "index_ids.json"):
            shutil.copy2(model_dir / name, out / name)
        manifest["index"] = "train + gallery photos (evaluation)"

    (out / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False))

    results_path = ROOT / "evals" / "results" / f"{model_name}.json"
    results = json.loads(results_path.read_text()) if results_path.exists() else {}
    manifest.update(
        {
            "version": version,
            "abstain_threshold": results.get("val_threshold", 0.75),
            "calibration": results.get("calibration", {}).get("calibrator"),
            "eval": {
                "recall@1": results.get("test_site", {}).get("recall@1"),
                "recall@5": results.get("test_site", {}).get("recall@5"),
                "test_places": results.get("test_site", {}).get("n_known"),
            },
            "places_in_catalog": len(catalog),
            "files": {name: sha256(out / name) for name in (*BUNDLE_FILES, "catalog.json")},
        }
    )
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return out


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small")
    parser.add_argument("--version")
    parser.add_argument(
        "--all-photos", action="store_true", help="index every photo (production release)"
    )
    args = parser.parse_args(argv)
    out = build(args.model, args.version, all_photos=args.all_photos)
    size = sum(f.stat().st_size for f in out.iterdir()) / 1e6
    print(f"Bundle ready: {out} ({size:.0f} MB)")


if __name__ == "__main__":
    main()
