import json

from data_pipeline.models import Place
from data_pipeline.moviescenemap import (
    haversine_m,
    iter_raw_rows,
    merge_places,
    rows_to_places,
    same_name,
)


def place(name, lat, lon, qid=None, pop=0, source="wikidata"):
    return Place(
        name=name,
        wikidata_qid=qid,
        city="Mumbai",
        country="India",
        lat=lat,
        lon=lon,
        popularity=pop,
        source=source,
    )


def test_haversine_is_roughly_right():
    # Gateway of India to Taj Mahal Palace hotel is about 150-200 m
    d = haversine_m(18.9220, 72.8347, 18.9217, 72.8332)
    assert 100 < d < 250


def test_same_name_ignores_case_accents_and_filler_words():
    assert same_name("The Gateway of India", "gateway india")
    assert same_name("Café Mondegar", "Cafe Mondegar")
    assert not same_name("Marine Drive", "Juhu Beach")


def test_geojson_rows_skip_games_and_far_away_places(tmp_path):
    f = tmp_path / "msm.geojson"
    f.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "geometry": {"type": "Point", "coordinates": [72.8347, 18.922]},
                        "properties": {
                            "name": "Gateway of India",
                            "wikidata": "Q200",
                            "kind": "film",
                            "production_count": 12,
                        },
                    },
                    {
                        "geometry": {"type": "Point", "coordinates": [72.83, 18.93]},
                        "properties": {"name": "Story Place", "kind": "game"},
                    },
                    {
                        "geometry": {"type": "Point", "coordinates": [2.35, 48.85]},
                        "properties": {"name": "Paris spot", "kind": "film"},
                    },
                ],
            }
        )
    )
    places = rows_to_places(iter_raw_rows(f))
    assert [p.name for p in places] == ["Gateway of India"]
    assert places[0].wikidata_qid == "Q200"
    assert places[0].popularity == 120


def test_csv_rows_work_too(tmp_path):
    f = tmp_path / "msm.csv"
    f.write_text(
        "title,latitude,longitude,qid\nMarine Drive,18.9440,72.8230,"
        "http://www.wikidata.org/entity/Q1415366\n"
    )
    places = rows_to_places(iter_raw_rows(f))
    assert places[0].wikidata_qid == "Q1415366"


def test_merge_by_qid_then_by_name_and_distance():
    base = [
        place("Gateway of India", 18.9220, 72.8347, qid="Q200", pop=50),
        place("Marine Drive", 18.9440, 72.8230, qid="Q1415366"),
    ]
    extra = [
        place("Gateway Of India", 18.9221, 72.8348, qid="Q200", pop=120, source="moviescenemap"),
        place("Marine drive", 18.9441, 72.8231, source="moviescenemap"),
        place("Juhu Beach", 19.0988, 72.8267, source="moviescenemap"),
    ]
    merged, dupes = merge_places(base, extra)
    assert dupes == 2
    assert len(merged) == 3
    assert merged[0].popularity == 120  # higher popularity kept
    assert merged[0].source == "wikidata"  # original record kept
