from data_pipeline.config import city_by_slug
from data_pipeline.landmarks import PUBLIC_PLACE_TYPES, parse_landmark_rows

E = "http://www.wikidata.org/entity/"


def lit(v):
    return {"type": "literal", "value": v}


def test_landmark_rows_become_spots():
    jaipur = city_by_slug("mumbai")  # any configured city
    rows = [
        {
            "loc": {"value": E + "Q1"},
            "locLabel": lit("Hawa Mahal"),
            "coord": lit("Point(75.8267 26.9239)"),
            "commonscat": lit("Hawa Mahal"),
            "sitelinks": lit("60"),
            "image": lit("http://commons.wikimedia.org/wiki/Special:FilePath/Hawa%20Mahal.jpg"),
        },
        {
            "loc": {"value": E + "Q1"},
            "locLabel": lit("Hawa Mahal"),  # repeated row
            "coord": lit("Point(75.8267 26.9239)"),
            "sitelinks": lit("60"),
        },
        {
            "loc": {"value": E + jaipur.wikidata_qid},
            "locLabel": lit("Jaipur"),  # the city itself
            "coord": lit("Point(75.8 26.9)"),
            "sitelinks": lit("200"),
        },
    ]
    places = parse_landmark_rows(rows, jaipur)
    assert [p.name for p in places] == ["Hawa Mahal"]
    assert places[0].precision == "spot"
    assert places[0].image == "Hawa Mahal.jpg"
    assert places[0].popularity == 60


def test_no_private_place_types():
    private = {
        "Q27686": "hotel",
        "Q3947": "house",
        "Q699405": "residence",
        "Q1021645": "office building",
        "Q11755880": "residential building",
    }
    assert not set(private) & set(PUBLIC_PLACE_TYPES)


def test_merge_adds_the_mumbai_spot_list_and_keeps_mumbai_only(tmp_path, monkeypatch):
    import json

    from data_pipeline import merge

    def write(path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))

    def place(name, qid, city, lat, lon, **extra):
        return {"name": name, "wikidata_qid": qid, "city": city, "country": "India",
                "lat": lat, "lon": lon, "source": "t", **extra}  # fmt: skip

    gateway = place("Gateway of India", "Q1", "Mumbai", 18.92, 72.83)
    hawa = place("Hawa Mahal", "Q2", "Jaipur", 26.92, 75.82)
    juhu = place("Juhu Beach", "Q3", "Mumbai", 19.10, 72.83, rank=4)  # rank: not a Place field
    write(tmp_path / "wikidata" / "places.jsonl", [gateway, hawa])
    write(tmp_path / "mumbai" / "places.jsonl", [gateway, juhu])
    monkeypatch.setattr(merge, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(merge, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(merge, "MERGED", tmp_path / "merged.jsonl")
    counts = merge.run()
    names = [json.loads(x)["name"] for x in (tmp_path / "merged.jsonl").read_text().splitlines()]
    assert names == ["Gateway of India", "Juhu Beach"]  # Juhu added, Jaipur dropped
    assert counts["mumbai_spots_new"] == 1 and counts["other_cities_dropped"] == 1
