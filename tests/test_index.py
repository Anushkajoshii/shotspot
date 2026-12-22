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


def test_production_index_includes_held_out_photos(tmp_path):
    import json

    from ml.datasets import Row, write_splits
    from ml.index import build_from_embeddings

    rows = [
        Row(1, "Q1", "train", "train", "a"),
        Row(2, "Q2", "test", "gallery", "b"),
        Row(3, "Q2", "test", "query", "c"),
        Row(4, "Q3", "unknown", "query", "d"),
    ]
    write_splits(rows, tmp_path / "splits.csv")
    vecs = l2_normalise(np.random.default_rng(1).normal(size=(4, 8)))
    np.save(tmp_path / "embeddings.npy", vecs)
    np.save(tmp_path / "photo_ids.npy", np.array([1, 2, 3, 4]))
    (tmp_path / "embed_info.json").write_text(json.dumps({"model": "m"}))
    evaluation = build_from_embeddings(tmp_path, tmp_path / "splits.csv")
    production = build_from_embeddings(tmp_path, tmp_path / "splits.csv", all_photos=True)
    assert sorted(evaluation.photo_ids) == [1, 2]  # held-out photos stay out of eval
    assert sorted(production.photo_ids) == [1, 2, 3, 4]  # users get every photo
    assert production.n_places == 3
    # Mumbai only (ADR-024): the catalogue limits the index, and the home
    # page's sample photos are never in it.
    mumbai = build_from_embeddings(
        tmp_path, tmp_path / "splits.csv", all_photos=True,
        allowed_places={"Q1", "Q2"}, exclude=frozenset({3}),
    )  # fmt: skip
    assert sorted(mumbai.photo_ids) == [1, 2]


def test_a_retired_photo_never_answers(monkeypatch):
    from ml import index as module

    index, centres = make_index()
    monkeypatch.setattr(module, "RETIRED_PHOTO_IDS", frozenset({20, 21, 22, 23}))
    kept = Index(index.faiss_index, index.photo_ids, index.place_keys)
    assert index.search(centres[[2]])[0][0].place_key == "Q2"
    hits = kept.search(centres[[2]], k_photos=16)[0]
    assert "Q2" not in {h.place_key for h in hits}
    assert sum(h.votes for h in hits) == 16  # the next photos took their places


def test_a_retired_photo_is_not_built_into_a_new_index(tmp_path, monkeypatch):
    import json

    from ml import index as module
    from ml.datasets import Row, write_splits

    monkeypatch.setattr(module, "RETIRED_PHOTO_IDS", frozenset({2}))
    rows = [Row(i, "Q1", "train", "train", "a") for i in (1, 2, 3)]
    write_splits(rows, tmp_path / "splits.csv")
    np.save(tmp_path / "embeddings.npy", l2_normalise(np.eye(3, 8)))
    np.save(tmp_path / "photo_ids.npy", np.array([1, 2, 3]))
    (tmp_path / "embed_info.json").write_text(json.dumps({"model": "m"}))
    built = module.build_from_embeddings(tmp_path, tmp_path / "splits.csv")
    assert built.photo_ids == [1, 3]
