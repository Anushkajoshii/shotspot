"""The Mumbai spot list, Mumbai film titles and TMDB stills (ADR-022)."""

from __future__ import annotations

from data_pipeline import mumbai, mumbai_titles, tmdb_stills
from data_pipeline.models import Place


def place(name: str, **kw) -> Place:
    qid = f"Q{abs(hash(name)) % 10**6}"
    base = dict(name=name, city="Mumbai", country="India", lat=18.92, lon=72.83,
                precision="spot", source="test", wikidata_qid=qid)  # fmt: skip
    return Place(**{**base, **kw})


def test_spot_list_keeps_public_places_and_drops_studios_and_private():
    places = [
        place("Gateway of India", popularity=44),
        place("Film City"),
        place("Mehboob Studio"),
        place("Lodha World One"),
        place("Taj Mahal Palace Hotel"),
        place("Marine Drive", popularity=18),
        place("Mumbai", precision="city"),
        place("India Gate", city="Delhi"),
    ]
    names = [p.name for p in mumbai.spot_list(places)]
    assert names == ["Gateway of India", "Marine Drive"]


def test_spot_list_drops_duplicates_by_key():
    a = place("Banganga Tank", wikidata_qid="Q1")
    assert len(mumbai.spot_list([a, a.model_copy()])) == 1


def entity(lat: float, lon: float, **extra) -> dict:
    coord = {"latitude": lat, "longitude": lon}
    return {
        "id": "Q42",
        "labels": {"en": {"value": "Banganga Tank"}},
        "claims": {"P625": [{"mainsnak": {"datavalue": {"value": coord}}}], **extra},
        "sitelinks": {"enwiki": {}, "hiwiki": {}},
    }  # fmt: skip


def test_entity_inside_mumbai_becomes_a_spot():
    p = mumbai.entity_to_place(entity(18.946, 72.794))
    assert p and p.name == "Banganga Tank" and p.popularity == 2 and p.precision == "spot"


def test_entity_outside_mumbai_or_without_coordinates_is_dropped():
    assert mumbai.entity_to_place(entity(28.61, 77.21)) is None  # Delhi
    assert (
        mumbai.entity_to_place({"id": "Q1", "labels": {"en": {"value": "x"}}, "claims": {}}) is None
    )


def test_titles_one_per_film_and_no_lists():
    pages = [
        {"pageid": 1, "title": "Dhobi Ghat (film)"},
        {"pageid": 2, "title": "List of films shot in Mumbai"},
        {"pageid": 3, "title": "Dhobi Ghat (film)"},
        {"pageid": 4, "title": "No Wikidata"},
    ]
    prods = mumbai_titles.to_productions(pages, {1: "Q1", 2: "Q2", 3: "Q1"})
    assert [(p.title, p.wikidata_qid) for p in prods] == [("Dhobi Ghat (film)", "Q1")]
    assert prods[0].source_url == "https://en.wikipedia.org/wiki/Dhobi_Ghat_(film)"


def test_backdrops_without_text_only_best_voted_first():
    images = {"backdrops": [
        {"file_path": "/a.jpg", "iso_639_1": "en", "vote_count": 9},
        {"file_path": "/b.jpg", "iso_639_1": None, "vote_count": 1},
        {"file_path": "/c.jpg", "iso_639_1": None, "vote_count": 5},
    ]}  # fmt: skip
    assert [b["file_path"] for b in tmdb_stills.pick_backdrops(images)] == ["/c.jpg", "/b.jpg"]
    assert len(tmdb_stills.pick_backdrops(images, limit=1)) == 1


def test_alias_inside_a_longer_mention_matches_the_spot():
    from data_pipeline.extract import Mention, match_place

    cst = place("Chhatrapati Shivaji Maharaj Terminus", wikidata_qid="Q1")
    chowpatty = place("Girgaum Chowpatty", wikidata_qid="Q2")
    q = "The film was shot at the station in Mumbai."

    def m(text: str):
        return Mention(place=text, city="Mumbai", quote=q, confidence=0.9)

    assert match_place(m("Mumbai's Victoria Terminus station"), "Mumbai", [cst, chowpatty]) == cst
    assert match_place(m("the beach at Chowpatty"), "Mumbai", [cst, chowpatty]) == chowpatty
    assert match_place(m("a set in Mumbai"), "Mumbai", [cst, chowpatty]) is None


def test_entity_without_coordinates_uses_the_fallback():
    e = {"id": "Q54859383", "labels": {"en": {"value": "Juhu Beach"}}, "claims": {}}
    p = mumbai.entity_to_place(e, fallback=(19.0988, 72.8265))
    assert p and p.lat == 19.0988


def test_street_photos_must_face_the_spot_and_be_near():
    from data_pipeline import mapillary

    spot = place("Gateway of India", lat=18.9220, lon=72.8347)

    def item(i: str, lat: float, lon: float, heading: float, seq: str = "s") -> dict:
        return {"id": i, "thumb_1024_url": "https://x/y.jpg", "compass_angle": heading,
                "geometry": {"coordinates": [lon, lat]}, "sequence": seq}  # fmt: skip

    south = 18.9220 - 50 / 111_320  # 50 m south of the spot: it lies due north
    items = [
        item("faces", south, 72.8347, 5.0),
        item("away", south, 72.8347, 185.0),
        item("too-close", 18.92201, 72.8347, 0.0),
        item("too-far", 18.9220 - 400 / 111_320, 72.8347, 0.0),
    ]
    assert [p.photo_id for p in mapillary.facing(spot, items, 10)] == ["faces"]


def test_street_photos_at_most_three_per_sequence():
    from data_pipeline import mapillary

    spot = place("Gateway of India", lat=18.9220, lon=72.8347)
    items = [
        {"id": str(i), "thumb_1024_url": "u", "compass_angle": 0.0, "sequence": "one",
         "geometry": {"coordinates": [72.8347, 18.9220 - (30 + i) / 111_320]}}
        for i in range(6)
    ]  # fmt: skip
    assert len(mapillary.facing(spot, items, 10)) == 3


def test_top_spots_keeps_best_refs_per_spot():
    import numpy as np

    from evals.mumbai_labels import top_spots

    refs = np.array([[1.0, 0], [0.9, 0.1], [0.8, 0.2], [0.0, 1.0]], dtype=np.float32)
    keys = np.array(["A", "B", "A", "C"])
    out = top_spots(np.array([1.0, 0], dtype=np.float32), refs, keys, n_spots=2, n_refs=2)
    assert [k for k, _, _ in out] == ["A", "B"]
    assert out[0][2] == [0, 2]
    assert out[1][2] == [1]


def test_decide_needs_enough_inliers_and_a_clear_winner():
    from evals.mumbai_labels import decide

    assert decide([{"place": "A", "inliers": 10}], 30) is None
    assert decide([{"place": "A", "inliers": 80}, {"place": "B", "inliers": 5}], 30)["place"] == "A"
    # Two spots both verified strongly: too close to call, no label.
    assert decide([{"place": "A", "inliers": 80}, {"place": "B", "inliers": 45}], 30) is None


def test_splits_are_stable_and_spot_ranking_uses_best_photo():
    import numpy as np

    from evals.mumbai_eval import split_of, spot_ranking

    assert split_of("Q4633386") == split_of("Q4633386")
    assert {split_of(f"film{i}") for i in range(200)} == {"train", "val", "test"}
    g = np.array([[0.2, 1.0], [1.0, 0.0], [0.9, 0.1]], dtype=np.float32)
    ranked = spot_ranking(np.array([1.0, 0.0], dtype=np.float32), g, np.array(["A", "B", "A"]))
    assert [k for k, _ in ranked] == ["B", "A"]


def test_confusable_batches_put_look_alikes_together():
    import numpy as np

    from ml.train import ConfusableBatches, centroids

    labels = [0] * 4 + [1] * 4 + [2] * 4 + [3] * 2
    emb = np.array(
        [[1, 0, 0]] * 4 + [[0.95, 0.3, 0]] * 4 + [[0, 1, 0]] * 4 + [[0, 0, 1]] * 2,
        dtype=np.float32,
    )
    c, labs = centroids(emb, labels)
    s = ConfusableBatches(labels, per_place=2, batch_size=4, neighbours=1, focus={0}, focus_share=1)
    s.set_neighbours(c, labs)
    assert s.near[0] == [1]  # the closest place to 0 is its look-alike 1
    batch = next(iter(s))
    assert len(batch) == 4
    assert {labels[i] for i in batch} == {0, 1}


def test_openverse_keeps_free_licences_and_skips_commons_copies():
    from data_pipeline.mumbai_search import openverse_licence, parse_openverse

    assert openverse_licence("by-sa", "2.0") == "CC BY-SA 2.0"
    results = [
        {
            "id": "a",
            "url": "https://x/a.jpg",
            "license": "by",
            "license_version": "2.0",
            "source": "flickr",
            "creator": "Asha",
        },
        {
            "id": "b",
            "url": "https://x/b.jpg",
            "license": "by-nc",
            "license_version": "2.0",
            "source": "flickr",
        },
        {"id": "c", "url": "https://x/c.jpg", "license": "cc0", "source": "wikimedia"},
    ]
    found = parse_openverse(results, "Q1", "Gateway of India Mumbai")
    assert [f.ref_id for f in found] == ["oa"]
    assert found[0].source == "openverse:flickr" and found[0].author == "Asha"


def test_extra_photos_join_the_index_once_and_only_for_known_places(tmp_path):
    import numpy as np

    from ml.index import _add_extra

    extra = tmp_path / "extra.npz"
    np.savez(
        extra,
        photo_ids=np.array(["c11", "c12", "m5", "o9"]),
        place_keys=np.array(["Q1", "Q1", "Q2", "Q404"]),
        vectors=np.eye(4, 3, dtype=np.float32),
    )
    matrix = np.zeros((2, 3), dtype=np.float32)
    m, ids, keys = _add_extra(matrix, [11, 20], ["Q1", "Q3"], extra, {"Q1", "Q2", "Q3"})
    # c11 is already indexed as 11; o9's place isn't in the catalogue.
    assert ids == [11, 20, 12, "m5"]
    assert keys == ["Q1", "Q3", "Q1", "Q2"]
    assert m.shape == (4, 3)
    # A sample photo (c12) is never added.
    _, ids, _ = _add_extra(matrix, [11, 20], ["Q1", "Q3"], extra, {"Q1", "Q2"}, frozenset({12}))
    assert ids == [11, 20, "m5"]
