from data_pipeline.config import city_by_slug
from data_pipeline.landmarks import PUBLIC_PLACE_TYPES, parse_landmark_rows

E = "http://www.wikidata.org/entity/"


def lit(v):
    return {"type": "literal", "value": v}


def test_landmark_rows_become_spots():
    jaipur = city_by_slug("jaipur")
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
