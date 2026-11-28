import numpy as np
import pytest

faiss = pytest.importorskip("faiss")

from ml.embedders import l2_normalise  # noqa: E402
from ml.index import Index, build_hnsw  # noqa: E402


def make_index(tmp_path=None):
    rng = np.random.default_rng(0)
    centres = l2_normalise(rng.normal(size=(5, 32)))
    vecs, ids, keys = [], [], []
    for p, c in enumerate(centres):
        for i in range(4):
            vecs.append(c + 0.05 * rng.normal(size=32))
            ids.append(p * 10 + i)
            keys.append(f"Q{p}")
    vecs = l2_normalise(np.array(vecs))
    return Index(build_hnsw(vecs), ids, keys, {"version": "test"}), centres


def test_search_ranks_places_by_best_photo():
    index, centres = make_index()
    hits = index.search(centres[[2]], k_photos=20)[0]
    assert hits[0].place_key == "Q2"
    assert hits[0].score > 0.9
    assert len({h.place_key for h in hits}) == len(hits)  # one entry per place


def test_gps_filter_limits_places():
    index, centres = make_index()
    hits = index.search(centres[[2]], allowed_places={"Q0", "Q4"})[0]
    assert {h.place_key for h in hits} <= {"Q0", "Q4"}


def test_save_and_load_round_trip(tmp_path):
    index, centres = make_index()
    index.save(tmp_path)
    loaded = Index.load(tmp_path)
    assert loaded.manifest["version"] == "test"
    assert loaded.n_places == 5
    assert loaded.search(centres[[1]])[0][0].place_key == "Q1"
