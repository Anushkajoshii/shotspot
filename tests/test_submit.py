"""POST /submit, against a fake Supabase."""

from __future__ import annotations

import json

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from api.main import create_app
from api.settings import Settings
from api.submissions import SubmissionIn, SubmissionStore
from api.upload_log import UploadLog
from tests.test_api import make_recogniser

GOOD = {
    "production": "Kantaar",
    "place": "Palolem Beach",
    "city": "Goa",
    "link": "https://example.org/kantaar-shoot",
    "note": "The beach song was shot here.",
}


@pytest.fixture
def stored():
    return []


def make_client(stored, daily_cap=300, enabled=True, status=201):
    def handler(request: httpx.Request) -> httpx.Response:
        stored.append(request)
        return httpx.Response(status)

    settings = Settings(
        SHOTSPOT_RATE_LIMIT_PER_MINUTE=50,
        SUPABASE_URL="",
        SUPABASE_SERVICE_ROLE_KEY="",
        GROQ_API_KEY="",
    )
    store = SubmissionStore(
        "https://db.example.supabase.co" if enabled else "",
        "sb_secret_test",
        daily_cap=daily_cap,
        transport=httpx.MockTransport(handler),
    )
    app = create_app(
        settings,
        recogniser=make_recogniser(lambda: None),
        upload_log=UploadLog("", ""),
        submissions=store,
    )
    return TestClient(app)


def test_a_suggestion_is_stored_as_pending(stored):
    with make_client(stored) as c:
        r = c.post("/submit", json=GOOD)
    assert (r.status_code, r.json()) == (201, {"status": "received"})
    req = stored[0]
    assert req.url.path == "/rest/v1/submissions"
    row = json.loads(req.content)
    assert row == {
        "production_text": "Kantaar", "place_text": "Palolem Beach", "city": "Goa",
        "link": "https://example.org/kantaar-shoot", "note": "The beach song was shot here.",
        "status": "pending", "origin": "visitor",
    }  # fmt: skip
    assert "ip" not in json.dumps(row).lower()


def test_bots_get_the_same_reply_but_nothing_is_stored(stored):
    with make_client(stored) as c:
        r = c.post("/submit", json={**GOOD, "website": "http://spam.example"})
    assert (r.status_code, r.json()) == (201, {"status": "received"})
    assert stored == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("production", ""),
        ("production", "x"),
        ("place", "<script>alert(1)</script>"),
        ("link", "http://insecure.example"),
        ("link", "javascript:alert(1)"),
        ("note", "x" * 1001),
        ("city", "c" * 61),
    ],
)
def test_bad_fields_are_refused(stored, field, value):
    with make_client(stored) as c:
        r = c.post("/submit", json={**GOOD, field: value})
    assert r.status_code == 422
    assert stored == []


def test_control_characters_and_extra_spaces_are_cleaned():
    s = SubmissionIn(production="  Kantaar\x1b[31m  ", place="Palolem‮ Beach", note="a\n\nb")
    assert s.production == "Kantaar[31m"
    assert s.place == "Palolem Beach"
    assert s.note == "a b"


def test_three_suggestions_per_ten_minutes(stored):
    with make_client(stored) as c:
        codes = [c.post("/submit", json=GOOD).status_code for _ in range(4)]
    assert codes == [201, 201, 201, 429]


def test_daily_cap_outage_and_switched_off_give_503(stored):
    with make_client(stored, daily_cap=1) as c:
        assert c.post("/submit", json=GOOD).status_code == 201
        r = c.post("/submit", json=GOOD)
        assert (r.status_code, r.json()) == (503, {"error": "submit_unavailable"})
    with make_client(stored, status=500) as c:
        assert c.post("/submit", json=GOOD).status_code == 503
    with make_client([], enabled=False) as c:
        assert c.post("/submit", json=GOOD).status_code == 503


def test_optional_fields_may_be_left_out(stored):
    with make_client(stored) as c:
        assert (
            c.post("/submit", json={"production": "Kantaar", "place": "Palolem"}).status_code == 201
        )
    row = json.loads(stored[0].content)
    assert (row["city"], row["link"], row["note"]) == (None, None, None)
