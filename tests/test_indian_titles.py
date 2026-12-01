from data_pipeline.indian_titles import parse_rows


def row(qid, label, kind="film", date=None, links=10):
    r = {
        "item": {"value": f"http://www.wikidata.org/entity/{qid}"},
        "itemLabel": {"value": label},
        "kind": {"value": kind},
        "sitelinks": {"value": str(links)},
    }
    if date:
        r["date"] = {"value": date}
    return r


def test_one_title_each_with_its_first_release_year():
    titles = parse_rows([
        row("Q1", "3 Idiots", date="2009-12-25T00:00:00Z"),
        row("Q1", "3 Idiots", date="2010-03-01T00:00:00Z"),  # a later release abroad
        row("Q2", "Sacred Games", kind="series", date="2018-07-06T00:00:00Z"),
        row("Q3", "Q3"),  # no English name
    ])  # fmt: skip
    assert [(t.wikidata_qid, t.title, t.type, t.year) for t in titles] == [
        ("Q1", "3 Idiots", "film", 2009),
        ("Q2", "Sacred Games", "series", 2018),
    ]
