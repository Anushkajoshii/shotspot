"""ShotGuessr's rounds (data_pipeline/guessr_rounds.py, ADR-029)."""

import json

from data_pipeline.guessr_rounds import OUT, build, difficulty, skipped_photos

PHOTO = {
    "url": "https://upload.wikimedia.org/x.jpg",
    "author": "A",
    "licence": "CC BY-SA 4.0",
    "source_url": "https://commons.wikimedia.org/wiki/File:X.jpg",
}


def spot(name, lat, lon, **kw):
    photo = {**PHOTO, "url": f"https://upload.wikimedia.org/{name}.jpg"}
    return {"name": name, "lat": lat, "lon": lon, "precision": "spot", "photo": photo, **kw}


def test_only_spots_with_a_free_licence_on_commons_become_rounds():
    catalog = {
        "Q1": spot("Gateway", 18.922, 72.8347),
        "Q2": spot("Taj", 18.9217, 72.8332),  # 160 m away: a lookalike neighbour
        "Q3": spot("NC photo", 19.0, 72.8, photo={**PHOTO, "licence": "CC BY-NC 2.0"}),
        "Q4": spot("Elsewhere", 19.0, 72.8, photo={**PHOTO, "url": "https://evil.example/x.jpg"}),
        "Q5": spot("No photo", 19.0, 72.8, photo=None),
        "Q6": {**spot("Mumbai", 19.07, 72.87), "precision": "city"},
    }
    rounds = build(catalog, {"Q1": 44, "Q2": 10})
    assert [r["key"] for r in rounds] == ["Q1", "Q2"]
    assert rounds[0]["neighbours"] == 1 and rounds[0]["author"] == "A"


def test_fame_counts_most_and_neighbours_add_a_little():
    assert difficulty(0, 0.0) == "easy"
    assert difficulty(25, 0.0) == "medium"  # famous but in crowded South Mumbai
    assert difficulty(0, 1.0) == "hard"  # nobody's heard of it


def test_a_photo_that_gives_the_answer_away_is_never_a_round():
    board = {**PHOTO, "url": "https://upload.wikimedia.org/board.jpg"}
    catalog = {"Q1": spot("Gateway", 18.922, 72.8347), "Q2": spot("Parel", 19.0, 72.8, photo=board)}
    assert [r["key"] for r in build(catalog, skip=frozenset({board["url"]}))] == ["Q1"]


def test_two_spots_with_one_photo_make_one_round():
    catalog = {k: spot(k, 18.9, 72.8, photo=PHOTO) for k in ("Q1", "Q2")}
    assert [r["key"] for r in build(catalog)] == ["Q1"]


def test_the_published_game_has_no_skipped_photo_and_none_twice():
    photos = [r["photo"] for r in json.loads(OUT.read_text())]
    assert not skipped_photos() & set(photos)
    assert len(photos) == len(set(photos))
