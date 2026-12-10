import json

from PIL import Image

from data_pipeline.config import ROOT
from ml import external
from ml.datasets import dhash


def make_gld(tmp_path, n_per=4):
    d = tmp_path / "gld"
    (d / "images").mkdir(parents=True)
    (d / "categories.csv").write_text(
        "landmark_id,category\n"
        "1,http://commons.wikimedia.org/wiki/Category:Gateway_of_India\n"
        "2,http://commons.wikimedia.org/wiki/Category:Eiffel_Tower\n"
        "3,http://commons.wikimedia.org/wiki/Category:Marine_Drive,_Mumbai\n"
        "4,http://commons.wikimedia.org/wiki/Category:Lonely_Tower\n"
    )
    rows = []
    for lm in (1, 2, 3, 4):
        for i in range(n_per if lm != 4 else 2):
            pid = f"{lm:x}{i:015x}"
            p = d / "images" / str(lm) / f"{pid}.jpg"
            p.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (64, 48), (40 * lm, 10 * i, 90)).save(p)
            rows.append({"id": pid, "landmark_id": lm, "shard": 0,
                         "path": str(p.relative_to(d))})  # fmt: skip
    (d / "photos.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return d


PLACES = [
    {"name": "Gateway of India", "city": "Mumbai", "commons_category": "Gateway of India"},
    {"name": "Marine Drive", "city": "Mumbai", "commons_category": "Queen's Necklace"},
]


def test_our_places_never_train_as_extra_landmarks(tmp_path, monkeypatch):
    monkeypatch.setattr(external, "ROOT", tmp_path)
    d = make_gld(tmp_path)
    rows, report = external.gldv2_rows(PLACES, gld_dir=d, min_photos=3)
    # Gateway is matched by category, Marine Drive by "Name, City".
    assert {r.place_key for r in rows} == {"gld:2"}
    assert all(r.split == "train" and r.role == "train" and r.photo_id < 0 for r in rows)
    assert report["dropped: landmark is one of our places"] == 8
    assert report["landmarks"] == 1  # landmark 4 has too few photos


def test_near_duplicates_of_our_photos_are_dropped(tmp_path, monkeypatch):
    monkeypatch.setattr(external, "ROOT", tmp_path)
    d = make_gld(tmp_path)
    one = next((d / "images" / "2").iterdir())
    rows, report = external.gldv2_rows(PLACES, gld_dir=d, min_photos=3, our_hashes=[dhash(one)])
    assert report["dropped: near-duplicate of our photo"] >= 1
    assert one.name.removesuffix(".jpg") not in {r.path.split("/")[-1][:-4] for r in rows}


def test_cap_keeps_whole_landmarks(tmp_path, monkeypatch):
    monkeypatch.setattr(external, "ROOT", tmp_path)
    d = make_gld(tmp_path)
    rows, _ = external.gldv2_rows([], gld_dir=d, min_photos=3, max_photos=5)
    assert len(rows) == 4  # one whole landmark fits, a second would pass the cap


def test_category_key():
    assert external.category_key("http://x/wiki/Category:Taj_Mahal%2C_Agra") == "taj mahal, agra"
    assert ROOT.exists()
