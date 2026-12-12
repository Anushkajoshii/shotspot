"""A wave-2 city's own bundle (ADR-035): the model, an index of that city's
photos only, and a catalogue of its spots.

The index is built the way Mumbai's is (ml/bundle.py): the earlier dataset's
photos of the city's spots, plus the city's verified collection exported by
`SHOTSPOT_CITY=<city> evals.mumbai_eval --export-index`. `make release-eval`
then judges it on the city's frozen test set, so each city gets its own
index, calibrator and threshold.

Run it:  uv run python -m ml.city_bundle --city hyderabad [--model NAME]
Output:  bundles/<model>-<city>-<date>/
"""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from data_pipeline.config import city_by_slug, city_dir
from data_pipeline.io import read_jsonl

ROOT = Path(__file__).resolve().parent.parent
BUNDLES = ROOT / "bundles"
MODEL = "dinov2-small-ft-people"


def extra_file(city: str, model: str) -> Path:
    """The city's verified photos as vectors of this model; any other model's
    vectors would sit in a different space, so that is refused."""
    folder = city_dir(city)
    path = folder / ("index_extra.npz" if model == MODEL else f"index_extra-{model}.npz")
    if not path.exists():
        raise SystemExit(
            f"No {path.name} for {city}. Run: SHOTSPOT_CITY={city} uv run --group ml "
            f"python -m evals.mumbai_eval --export-index --model {model}"
        )
    with np.load(path) as z:
        made_by = str(z["model"]) if "model" in z.files else None
    if made_by != model:
        raise SystemExit(f"{path.name} holds {made_by} vectors, not {model}'s")
    return path


def catalog(city: str) -> dict[str, dict]:
    """The city's spots in the catalogue shape the API reads (no films yet:
    those come from the weekly job once the city goes live)."""
    out: dict[str, dict] = {}
    for p in read_jsonl(city_dir(city) / "places.jsonl"):
        out[p["wikidata_qid"]] = {
            "name": p["name"],
            "city": p["city"],
            "country": p["country"],
            "lat": p["lat"],
            "lon": p["lon"],
            "precision": p["precision"],
            "wikidata_qid": p["wikidata_qid"],
            "source": p["source"],
            "source_url": p["source_url"],
            "photo": None,
            "productions": [],
        }
    return out


def build(city: str, model: str = MODEL, version: str | None = None) -> Path:
    from ml.index import build_from_embeddings

    name = city_by_slug(city).slug
    model_dir = ROOT / "models" / model
    spots = catalog(name)
    index = build_from_embeddings(
        model_dir,
        all_photos=True,
        extra=extra_file(name, model),
        allowed_places=set(spots),
    )
    version = version or f"{model}-{datetime.now(UTC):%Y%m%d}-{name}"
    out = BUNDLES / version
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(model_dir / "model.onnx", out / "model.onnx")
    index.save(out)
    (out / "catalog.json").write_text(json.dumps(spots, ensure_ascii=False))
    manifest = json.loads((model_dir / "manifest.json").read_text())
    manifest.update(
        {
            "version": version,
            "city": name,
            "index": f"{name} photos (wave 2, ADR-035)",
            "photos_indexed": index.size,
            "places_indexed": index.n_places,
            "abstain_threshold": 0.75,  # until make release-eval fits the city's own
        }
    )
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--city", required=True)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--version")
    a = parser.parse_args(argv)
    out = build(a.city, a.model, a.version)
    m = json.loads((out / "manifest.json").read_text())
    print(f"{out}: {m['photos_indexed']} photos of {m['places_indexed']} spots")


if __name__ == "__main__":
    main()
