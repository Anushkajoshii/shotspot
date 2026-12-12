import json

import pytest

from data_pipeline import licence_check as lc


@pytest.mark.parametrize(
    "licence",
    [
        "CC0",
        "Public domain",
        "No restrictions",
        "Attribution",
        "CC BY 2.0",
        "CC BY-SA 4.0",
        "CC BY 3.0 pl",
    ],
)
def test_licences_anyone_may_reuse_pass(licence):
    assert lc.allowed(licence)


@pytest.mark.parametrize(
    "licence",
    [
        None,
        "",
        "CC BY-NC 4.0",
        "CC BY-ND 2.0",
        "CC BY-NC-SA 3.0",
        "All rights reserved",
        "TMDB",
        "GFDL",
    ],
)
def test_noncommercial_noderivs_missing_or_unknown_fail(licence):
    assert not lc.allowed(licence)


def test_a_tmdb_still_in_the_test_set_fails(tmp_path):
    path = tmp_path / "t.json"
    queries = [{"source": "refs", "id": "c1@Q1"}, {"source": "stills", "id": "tX"}]
    path.write_text(json.dumps({"queries": queries}))
    assert lc.check_test_set(path) == ["t.json: query tX is a TMDB still"]


def test_the_frozen_test_set_has_no_tmdb_stills():
    assert lc.check_test_set(lc.TEST_SET) == []


def test_v1_3_is_v1_2_without_its_one_still_and_the_release_sees_no_difference():
    from evals.mumbai_release import known_queries

    old = json.loads((lc.TEST_SET.parent / "mumbai-v1.2.json").read_text())
    new = json.loads(lc.TEST_SET.read_text())
    assert [q for q in old["queries"] if q["source"] != "stills"] == new["queries"]
    assert old["gallery"] == new["gallery"]
    assert known_queries(lc.TEST_SET.parent / "mumbai-v1.2.json") == known_queries(lc.TEST_SET)


def test_every_indexed_photo_needs_an_allowed_licence(tmp_path):
    (tmp_path / "index_ids.json").write_text(
        json.dumps({"photo_ids": [1, "m2", "o3", "k" + "a" * 16, 9, "s4"]})
    )
    licences = {"1": "CC BY 2.0", "m2": "CC BY-SA 4.0", "o3": "CC BY-NC 2.0", "s4": "CC0"}
    problems = lc.check_bundle(tmp_path, licences)
    assert problems == [
        f"{tmp_path.name}: indexed photo o3 has licence 'CC BY-NC 2.0'",
        f"{tmp_path.name}: indexed photo 9 has no licence record",
    ]


def test_committed_files_pass():
    assert lc.run(committed_only=True) == []
