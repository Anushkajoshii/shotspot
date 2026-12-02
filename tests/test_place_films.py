from data_pipeline.place_films import filming_sentences, parse_entity, plain, split_sentences

GATEWAY = (
    "The Mumbai-based video game ''Mumbai Gullies'' is expected to feature it."
    "<ref>{{Cite web|title=x|url=https://example.org}}</ref>\n\n"
    "Several films, such as ''[[Bhai-Bhai (1956 Hindi film)|Bhai-Bhai]]'' (1956), "
    "''[[Mr. X in Bombay]]'' (1964), ''[[Don (1978 film)|Don]]'' (1978) and "
    "''[[Phantom (2015 film)]]'' have been shot at the Gateway of India."
)


def test_keeps_every_title_in_a_filming_sentence():
    found = filming_sentences(GATEWAY)
    assert len(found) == 1
    sentence, titles = found[0]
    assert titles == [
        "Bhai-Bhai (1956 Hindi film)", "Mr. X in Bombay", "Don (1978 film)", "Phantom (2015 film)"
    ]  # fmt: skip
    assert plain(sentence).startswith("Several films, such as Bhai-Bhai (1956), Mr. X in Bombay")


def test_accepts_punctuation_inside_italics_and_italics_inside_links():
    text = (
        '* The station was a filming location for the "[[Jai Ho (song)|Jai Ho]]" in '
        "''[[Slumdog Millionaire]],''<ref>{{cite journal |title=t}}</ref> and for "
        "[[Ra.One|''Ra.One'']]."
    )
    [(_, titles)] = filming_sentences(text)
    assert titles == ["Slumdog Millionaire", "Ra.One"]


def test_ignores_gunfire_and_sentences_without_titles():
    text = (
        "A guard was shot dead at the gate in ''[[1993 Bombay bombings]]''.\n"
        "The promenade is often filmed by tourists."
    )
    assert filming_sentences(text) == []


def test_does_not_split_after_mr_or_inside_links():
    assert len(split_sentences("Mr. Bachchan shot here. It rained.")) == 2
    assert len(split_sentences("See [[St. Thomas. Church]] here. Next one.")) == 2


def _ent(p31, label="Don", year="+1978-05-12T00:00:00Z"):
    return {
        "labels": {"en": {"value": label}},
        "claims": {
            "P31": [{"mainsnak": {"datavalue": {"value": {"id": p31}}}}],
            "P577": [{"mainsnak": {"datavalue": {"value": {"time": year}}}}],
        },
    }


def test_only_films_and_series_become_productions():
    film = parse_entity("Q1", _ent("Q11424"))
    assert film and film.type == "film" and film.year == 1978 and film.wikidata_qid == "Q1"
    assert parse_entity("Q2", _ent("Q1259759")).type == "series"
    assert parse_entity("Q3", _ent("Q7366")) is None  # a song


def test_progress_is_saved_and_finished_places_are_skipped(tmp_path, monkeypatch):
    import json

    from data_pipeline import place_films as pf
    from data_pipeline.models import Production, Shot

    places = [
        {"name": f"P{i}", "wikidata_qid": f"Q{i}", "country": "India", "precision": "spot",
         "popularity": 100 - i}
        for i in range(1, 4)
    ]  # fmt: skip
    (tmp_path / "places_merged.jsonl").write_text("".join(json.dumps(p) + "\n" for p in places))
    monkeypatch.setattr(pf, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(pf, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(pf, "SAVE_EVERY", 1)
    seen = []

    def fake(client, place):
        seen.append(place["name"])
        if seen == ["P1", "P2"]:  # P2 fails the first time only
            raise TimeoutError
        prod = Production(title="Don", type="film", wikidata_qid="Q99", source="wikidata")
        shot = Shot(production_qid="Q99", place_key=place["wikidata_qid"], source="wikipedia")
        return [shot], {"Q99": prod}

    monkeypatch.setattr(pf, "shots_for_place", fake)
    assert pf.run(10) == (3, 2)
    assert pf.run(10) == (1, 1)  # only P2, which failed, is read again
    assert seen == ["P1", "P2", "P3", "P2"]
    out = tmp_path / "out"
    assert len(out.joinpath("shots.jsonl").read_text().splitlines()) == 3
    assert len(out.joinpath("productions.jsonl").read_text().splitlines()) == 1


def test_drops_clauses_where_filming_was_denied():
    text = (
        "The station was a filming location for ''[[Slumdog Millionaire]],'' and "
        "''[[Ra.One]],''; and is represented in the 2013 film ''[[The Attacks of 26/11]]'', "
        "though permission to film at the station was denied."
    )
    titles = [t for _, ts in filming_sentences(text) for t in ts]
    assert titles == ["Slumdog Millionaire", "Ra.One"]


def test_uses_the_all_languages_label_when_there_is_no_english_one():
    ent = _ent("Q11424")
    ent["labels"] = {"mul": {"value": "Slumdog Millionaire"}}
    assert parse_entity("Q125076", ent).title == "Slumdog Millionaire"


def test_a_list_sentence_is_not_a_scene_note(monkeypatch):
    from data_pipeline import place_films as pf
    from data_pipeline.models import Production

    text = (
        "Films such as ''[[Don (1978 film)|Don]]'' and ''[[Phantom (2015 film)]]'' were shot here. "
        "The 2013 film ''[[Jobs (film)|Jobs]]'' was shot in the tomb."
    )
    monkeypatch.setattr(pf, "article_wikitext", lambda c, q: ("Place", text))
    monkeypatch.setattr(
        pf, "resolve_titles", lambda c, ts: {t: f"Q{i + 1}" for i, t in enumerate(ts)}
    )
    monkeypatch.setattr(
        pf,
        "productions_for",
        lambda c, qs: {q: Production(title=q, type="film", wikidata_qid=q, source="w") for q in qs},
    )
    shots, _ = pf.shots_for_place(None, {"wikidata_qid": "Q9", "name": "Place"})
    notes = {s.production_qid: s.scene_note for s in shots}
    titles = sorted(["Don (1978 film)", "Phantom (2015 film)", "Jobs (film)"])
    jobs = f"Q{titles.index('Jobs (film)') + 1}"
    assert notes.pop(jobs) == "The 2013 film Jobs was shot in the tomb."
    assert set(notes.values()) == {None}
