"""The recognition pipeline: embed -> (GPS narrows) -> search -> decide.

1. The photo becomes an embedding (ONNX model, CPU).
2. If the photo or phone gave a location, only places within about 2 km
   are searched (ADR-005). If none of them match well, we fall back to
   searching everywhere.
3. Places are ranked by their best-matching reference photo.
4. The search signals become a calibrated probability that the answer is
       right (ml/calibrate.py); below the threshold chosen on val, the answer
       is "not a known spot"
   (ADR-004). We never guess where an unknown photo was taken.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from ml import preprocess
from ml.bundle import BUNDLE_FILES, sha256
from ml.calibrate import Calibrator
from ml.index import Index, PlaceHit
from ml.views import fuse, split_panels

Embedder = Callable[[list[Image.Image]], np.ndarray]
N_ALTERNATIVES = 3
# "Could also be" must be a real second guess, not the next row of the index:
# alternatives score near the top match, and a place in another country only
# if it is nearly a tie (a Marine Drive photo shouldn't suggest a beach in LA).
ALT_MAX_GAP = 0.12  # similarity below the top match
ALT_FAR_GAP = 0.03  # the same, for places in another country
MAX_CONFIDENCE = 0.99
# "Also in this view": a spot next to the answer that scored nearly as high.
# A photo across Oval Maidan or down D N Road shows several spots and its label
# names one. On the Mumbai test, this names the right spot for 6 of the 10
# wrong answers, and adds a spot to 9 of 226 answers (docs/failures.md).
IN_VIEW_KM = 0.3
IN_VIEW_GAP = 0.05


class BundleError(RuntimeError):
    """The model bundle is missing or damaged."""


@dataclass
class Recognition:
    status: str  # "match" | "not_known"
    place_key: str | None
    score: float
    alternatives: list[PlaceHit]
    used_gps: bool
    timings_ms: dict[str, float] = field(default_factory=dict)
    in_view: set[str] = field(default_factory=set)  # alternatives likely in the photo too
    # The whole image's embedding: kept in memory for a few minutes only, for a
    # frame-to-film proposal the visitor may send (api/frame_links.py).
    embedding: np.ndarray | None = field(default=None, repr=False)


def onnx_embedder(model_path: Path, threads: int | None = None) -> Embedder:
    import onnxruntime as ort

    opts = ort.SessionOptions()
    if threads:
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])

    def embed(images: list[Image.Image]) -> np.ndarray:
        return session.run(None, {"pixel_values": preprocess.batch(images)})[0]

    return embed


def verify_bundle(bundle_dir: Path) -> dict:
    """Check every file is present and matches the checksum in the manifest."""
    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.exists():
        raise BundleError(f"No manifest.json in {bundle_dir}")
    manifest = json.loads(manifest_path.read_text())
    for name, expected in manifest.get("files", {}).items():
        path = bundle_dir / name
        if not path.exists():
            raise BundleError(f"Bundle file missing: {name}")
        if sha256(path) != expected:
            raise BundleError(f"Bundle file damaged (checksum mismatch): {name}")
    missing = [n for n in (*BUNDLE_FILES, "catalog.json") if not (bundle_dir / n).exists()]
    if missing:
        raise BundleError(f"Bundle files missing: {missing}")
    return manifest


COVERS = Path(__file__).with_name("covers.json")


def with_covers(catalog: dict[str, dict]) -> dict[str, dict]:
    """A spot's photo was simply the first on file: an inscription for the
    Gateway of India, a map for a bridge. covers.json names a better one of its
    own Commons photos, chosen by eye. The search itself doesn't use these."""
    for key, cover in json.loads(COVERS.read_text()).items():
        if key in catalog:
            catalog[key] = {**catalog[key], "photo": cover["photo"]}
    return catalog


class Recogniser:
    def __init__(
        self,
        embed: Embedder,
        index: Index,
        catalog: dict[str, dict],
        threshold: float,
        version: str,
        gps_radius_m: float = 2000.0,
        calibrator: Calibrator | None = None,
    ):
        self.embed = embed
        self.index = index
        self.catalog = catalog
        # With a calibrator, "confidence" is the probability the answer is right and
        # the threshold is the calibrator's; otherwise raw similarity and threshold.
        self.calibrator = calibrator
        self.threshold = calibrator.threshold if calibrator else threshold
        self.version = version
        self.gps_radius_m = gps_radius_m
        # Where each place is: the calibrator treats places within a few hundred
        # metres of the top answer as the same site (ml/calibrate.py).
        self._coords = {
            k: (float(v["lat"]), float(v["lon"])) for k, v in catalog.items() if "lat" in v
        }
        keys = [k for k in catalog if k in set(index.place_keys)]
        self._gps_keys = keys
        self._gps_coords = np.radians(
            np.array([[catalog[k]["lat"], catalog[k]["lon"]] for k in keys], dtype=np.float64)
        ).reshape(-1, 2)

    @classmethod
    def from_bundle(
        cls, bundle_dir: Path, gps_radius_m: float = 2000.0, threads: int = 0
    ) -> Recogniser:
        manifest = verify_bundle(bundle_dir)
        catalog = with_covers(json.loads((bundle_dir / "catalog.json").read_text()))
        return cls(
            embed=onnx_embedder(bundle_dir / "model.onnx", threads=threads or None),
            index=Index.load(bundle_dir),
            catalog=catalog,
            threshold=float(manifest["abstain_threshold"]),
            version=manifest["version"],
            gps_radius_m=gps_radius_m,
            calibrator=(
                Calibrator.from_dict(manifest["calibration"])
                if manifest.get("calibration")
                else None
            ),
        )

    def warm_up(self) -> None:
        """Run one tiny search, so the first visitor after a start doesn't pay
        for ONNX Runtime and the index setting themselves up."""
        # Not one flat colour: that is refused before the search.
        self.recognise(Image.linear_gradient("L").convert("RGB"))

    def confidence(self, hits: list[PlaceHit]) -> float:
        """Probability the top answer is right (calibrated), or raw similarity."""
        if not hits:
            return 0.0
        if self.calibrator:
            # Never claim certainty: calibration wasn't fitted on cases that extreme.
            signals = self.calibrator.signals(hits, self._coords)
            return min(MAX_CONFIDENCE, float(self.calibrator.proba(signals)[0]))
        return hits[0].score

    def alternatives(self, hits: list[PlaceHit]) -> list[PlaceHit]:
        """Second guesses worth showing: close in score, and in the top
        match's city, then its country, before anywhere else."""
        if not hits:
            return []
        top = hits[0]
        here = self.catalog.get(top.place_key, {})

        def nearness(h: PlaceHit) -> int:
            there = self.catalog.get(h.place_key, {})
            if here.get("country") and there.get("country") == here.get("country"):
                return 0 if there.get("city") and there.get("city") == here.get("city") else 1
            return 2

        kept = [
            h
            for h in hits[1:]
            if top.score - h.score <= (ALT_FAR_GAP if nearness(h) == 2 else ALT_MAX_GAP)
        ]
        kept.sort(key=lambda h: (not self.in_view(top, h), nearness(h), -h.score))
        return kept[:N_ALTERNATIVES]

    def in_view(self, top: PlaceHit, other: PlaceHit) -> bool:
        """Next to the answer and nearly as similar: likely in the same photo."""
        a, b = self._coords.get(top.place_key), self._coords.get(other.place_key)
        if not a or not b or top.score - other.score > IN_VIEW_GAP:
            return False
        la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
        h = (
            math.sin((la2 - la1) / 2) ** 2
            + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
        )
        return 2 * 6371 * math.asin(math.sqrt(h)) <= IN_VIEW_KM

    def places_near(self, lat: float, lon: float) -> set[str]:
        """Indexed places within the GPS radius (haversine, vectorised)."""
        if not self._gps_keys:
            return set()
        la, lo = math.radians(lat), math.radians(lon)
        dlat = self._gps_coords[:, 0] - la
        dlon = self._gps_coords[:, 1] - lo
        a = (
            np.sin(dlat / 2) ** 2
            + math.cos(la) * np.cos(self._gps_coords[:, 0]) * np.sin(dlon / 2) ** 2
        )
        dist_m = 2 * 6_371_000 * np.arcsin(np.sqrt(a))
        return {self._gps_keys[i] for i in np.flatnonzero(dist_m <= self.gps_radius_m)}

    def recognise(
        self, image: Image.Image, lat: float | None = None, lon: float | None = None
    ) -> Recognition:
        t0 = time.perf_counter()
        if preprocess.is_blank(image):
            # The nearest photo in the index means nothing for a blank picture.
            return Recognition("not_known", None, 0.0, [], used_gps=False)
        # A stacked film collage is searched whole and frame by frame; each place
        # keeps its best match, so the one frame that shows the place can win.
        views = [image, *split_panels(image)]
        vec = self.embed(views)
        t1 = time.perf_counter()

        def search(allowed: set[str] | None = None) -> list[PlaceHit]:
            per_view = self.index.search(vec, allowed_places=allowed)
            return per_view[0] if len(views) == 1 else fuse(per_view)

        hits: list[PlaceHit] = []
        used_gps = False
        if lat is not None and lon is not None:
            nearby = self.places_near(lat, lon)
            if nearby:
                hits = search(nearby)
                used_gps = bool(hits) and self.confidence(hits) >= self.threshold
        if not used_gps:
            hits = search()  # no GPS, or nothing nearby matched well
        t2 = time.perf_counter()

        top = hits[0] if hits else None
        conf = self.confidence(hits)
        matched = top is not None and conf >= self.threshold
        alts = self.alternatives(hits) if matched else []
        return Recognition(
            status="match" if matched else "not_known",
            place_key=top.place_key if matched else None,
            score=conf,
            alternatives=alts,
            used_gps=used_gps,
            timings_ms={"embed": 1000 * (t1 - t0), "search": 1000 * (t2 - t1)},
            in_view={h.place_key for h in alts if top and self.in_view(top, h)},
            embedding=np.asarray(vec[0], dtype=np.float32) if matched else None,
        )
