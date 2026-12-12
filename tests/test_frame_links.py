"""Frame-to-film proposals (api/frame_links.py, ADR-031)."""

import json
import uuid

import httpx
import numpy as np
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.frame_links import FrameFilmIn, FrameLinkStore, RecentAnswers
from api.main import create_app
from api.settings import Settings
from api.upload_log import UploadLog
from tests.test_api import CENTRES, jpeg_bytes, make_recogniser


def test_answers_wait_a_few_minutes_and_are_taken_once():
    r = RecentAnswers(ttl_s=60, max_items=2)
    r.add("a", "Q0", 0.9, "v1", np.ones(4), now=0)
    assert r.take("a", now=30).place_key == "Q0"
    assert r.take("a", now=31) is None  # once only
    r.add("b", "Q0", 0.9, "v1", None, now=0)
    assert r.take("b", now=61) is None  # too late
    for k in "cde":
        r.add(k, "Q0", 0.9, "v1", None, now=100)
    assert r.take("c", now=100) is None  # the oldest made room
    assert r.take("e", now=100).embedding == []


def test_titles_are_plain_text():
    assert (
        FrameFilmIn(upload_id=uuid.uuid4(), title="  Dil   Chahta Hai ").title == "Dil Chahta Hai"
    )
    for bad in ("<b>x</b>", "x", "a" * 201):
        with pytest.raises(ValidationError):
            FrameFilmIn(upload_id=uuid.uuid4(), title=bad)


@pytest.fixture
def setup():
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/rest/v1/frame_links"
        sent.append(json.loads(request.content))
        return httpx.Response(201)

    store = FrameLinkStore(
        "https://db.example", "sb_secret_x", transport=httpx.MockTransport(handler)
    )
    state = {"vector": CENTRES[[0]]}
    settings = Settings(
        SUPABASE_URL="", SUPABASE_SERVICE_ROLE_KEY="", SHOTSPOT_RATE_LIMIT_PER_MINUTE=50
    )
    app = create_app(
        settings,
        recogniser=make_recogniser(lambda: state["vector"]),
        upload_log=UploadLog("", ""),
        frame_links=store,
    )
    with TestClient(app) as c:
        yield c, state, sent


def search(c):
    r = c.post("/recognise", files={"image": ("a.jpg", jpeg_bytes(), "image/jpeg")})
    assert r.status_code == 200
    return r.json()


def test_a_confident_answer_can_become_one_proposal_with_its_evidence(setup):
    c, _, sent = setup
    body = search(c)
    assert body["status"] == "match"
    r = c.post("/frame-film", json={"upload_id": body["upload_id"], "title": "Film A"})
    assert r.status_code == 204
    assert len(sent) == 1
    row = sent[0]
    assert row["place_key"] == "Q0" and row["title_text"] == "Film A"
    assert row["model_version"] == "test-v1" and 0 < row["confidence"] <= 1
    assert len(row["embedding"]) == CENTRES.shape[1]
    assert "status" not in row  # the database makes every proposal pending
    # The same search can't propose twice.
    c.post("/frame-film", json={"upload_id": body["upload_id"], "title": "Film B"})
    assert len(sent) == 1


def test_nothing_is_proposed_without_a_confident_answer(setup):
    c, state, sent = setup
    state["vector"] = -CENTRES[[0]]  # matches nothing
    body = search(c)
    assert body["status"] == "not_known"
    assert (
        c.post("/frame-film", json={"upload_id": body["upload_id"], "title": "Film A"}).status_code
        == 204
    )
    assert (
        c.post("/frame-film", json={"upload_id": str(uuid.uuid4()), "title": "Film A"}).status_code
        == 204
    )
    assert sent == []


def test_bots_get_the_same_reply_and_nothing_is_stored(setup):
    c, _, sent = setup
    body = search(c)
    r = c.post(
        "/frame-film", json={"upload_id": body["upload_id"], "title": "Film A", "website": "spam"}
    )
    assert r.status_code == 204 and sent == []
