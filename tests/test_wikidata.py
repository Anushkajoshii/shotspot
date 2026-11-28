from data_pipeline.config import city_by_slug
from data_pipeline.wikidata import parse_credit_rows, parse_location_rows, parse_point

E = "http://www.wikidata.org/entity/"
MUMBAI = city_by_slug("mumbai")


def uri(q):
    return {"type": "uri", "value": E + q}


def lit(v):
    return {"type": "literal", "value": v}


def row(prod, title, ptype, loc, loc_name, coord, ltype=None, pub=None, **extra):
    r = {
        "prod": uri(prod),
        "prodLabel": lit(title),
        "ptype": uri(ptype),
        "loc": uri(loc),
        "locLabel": lit(loc_name),
        "coord": lit(coord),
    }
    if ltype:
        r["ltype"] = uri(ltype)
    if pub:
        r["pubdate"] = lit(pub)
    r.update(extra)
    return r


def test_parse_point_puts_latitude_first():
    assert parse_point("Point(72.8347 18.922)") == (18.922, 72.8347)


def test_rows_become_clean_records():
    rows = [
        # Gateway of India, a spot, filmed in a film released 2004
        row(
            "Q1",
            "Film One",
            "Q11424",
            "Q200",
            "Gateway of India",
            "Point(72.8347 18.922)",
            ltype="Q4989906",
            pub="2004-01-01T00:00:00Z",
            commonscat=lit("Gateway of India"),
            sitelinks=lit("40"),
            image=lit(
                "http://commons.wikimedia.org/wiki/Special:FilePath/Gateway%20of%20India.jpg"
            ),
        ),
        # same pair again (OPTIONAL fields multiply rows) -> no duplicate
        row(
            "Q1",
            "Film One",
            "Q11424",
            "Q200",
            "Gateway of India",
            "Point(72.8347 18.922)",
            pub="2003-06-01T00:00:00Z",
        ),
        # a music video shot at city level
        row("Q2", "Song Two", "Q193977", "Q1156", "Mumbai", "Point(72.8777 19.076)"),
        # missing label (Wikidata returns the QID) -> skipped
        row("Q3", "Q3", "Q11424", "Q200", "Gateway of India", "Point(72.8347 18.922)"),
    ]
    out = parse_location_rows(rows, MUMBAI)

    prods = {p.wikidata_qid: p for p in out["productions"]}
    assert set(prods) == {"Q1", "Q2"}
    assert prods["Q1"].type == "film"
    assert prods["Q1"].year == 2003  # earliest release wins
    assert prods["Q2"].type == "music_video"

    places = {p.wikidata_qid: p for p in out["places"]}
    assert places["Q200"].precision == "spot"
    assert places["Q200"].commons_category == "Gateway of India"
    assert places["Q200"].popularity == 10 + 40
    assert places["Q200"].image == "Gateway of India.jpg"
    assert places["Q1156"].precision == "city"

    assert len(out["shots"]) == 2


def test_series_beats_film_when_item_has_both_types():
    rows = [
        row("Q9", "Show", "Q11424", "Q200", "Spot", "Point(72.8 18.9)"),
        row("Q9", "Show", "Q5398426", "Q200", "Spot", "Point(72.8 18.9)"),
    ]
    out = parse_location_rows(rows, MUMBAI)
    assert out["productions"][0].type == "series"


def test_credit_roles_come_from_the_property():
    rows = [
        {
            "prod": uri("Q1"),
            "person": uri("Q10"),
            "personLabel": lit("Actor A"),
            "prop": {"type": "uri", "value": "http://www.wikidata.org/prop/direct/P161"},
        },
        {
            "prod": uri("Q2"),
            "person": uri("Q11"),
            "personLabel": lit("Singer B"),
            "prop": {"type": "uri", "value": "http://www.wikidata.org/prop/direct/P175"},
        },
        {
            "prod": uri("Q1"),
            "person": uri("Q10"),
            "personLabel": lit("Actor A"),
            "prop": {"type": "uri", "value": "http://www.wikidata.org/prop/direct/P161"},
        },
    ]
    people, credits = parse_credit_rows(rows)
    assert {p.name for p in people} == {"Actor A", "Singer B"}
    assert [(c.production_qid, c.role) for c in credits] == [("Q1", "actor"), ("Q2", "singer")]
