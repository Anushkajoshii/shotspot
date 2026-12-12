"""Cloudflare Turnstile on writes (api/turnstile.py, ADR-033)."""

from __future__ import annotations

import asyncio
import urllib.parse

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from api.main import create_app
from api.settings import Settings
from api.submissions import SubmissionStore
from api.turnstile import HEADER, VERIFY_URL, Turnstile
from api.upload_log import UploadLog
from tests.test_api import make_recogniser
from tests.test_submit import GOOD


def cloudflare(seen: list[dict], answer: dict | None = None, status: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == VERIFY_URL
        seen.append(dict(urllib.parse.parse_qsl(request.content.decode())))
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, json=answer or {"success": True})

    return httpx.MockTransport(handler)


def check(t: Turnstile, token, ip="1.2.3.4") -> bool:
    return asyncio.run(t.passes(token, ip))


def test_off_without_a_secret():
    t = Turnstile("")
    assert not t.enabled and check(t, None)


def test_asks_cloudflare_with_the_secret_token_and_visitor():
    seen: list[dict] = []
    assert check(Turnstile("s3cret", cloudflare(seen)), "tok")
    assert seen == [{"secret": "s3cret", "response": "tok", "remoteip": "1.2.3.4"}]


def test_fails_closed():
    seen: list[dict] = []
    refused = cloudflare(seen, {"success": False, "error-codes": ["timeout-or-duplicate"]})
    assert not check(Turnstile("s", refused), "tok")
    assert not check(Turnstile("s", cloudflare(seen, status=500)), "tok")  # Cloudflare down
    assert not check(Turnstile("s", cloudflare(seen)), None)  # no token
    assert not check(Turnstile("s", cloudflare(seen)), "x" * 3000)  # absurd token
    assert len(seen) == 2  # the last two never reached Cloudflare


def make_client(turnstile: Turnstile, stored: list):
    settings = Settings(
        SHOTSPOT_RATE_LIMIT_PER_MINUTE=50, SUPABASE_URL="", SUPABASE_SERVICE_ROLE_KEY="",
        GROQ_API_KEY="",
    )  # fmt: skip
    store = SubmissionStore(
        "https://db.example.supabase.co", "sb_secret_test",
        transport=httpx.MockTransport(lambda r: stored.append(r) or httpx.Response(201)),
    )  # fmt: skip
    app = create_app(
        settings,
        recogniser=make_recogniser(lambda: None),
        upload_log=UploadLog("", ""),
        submissions=store,
        turnstile=turnstile,
    )
    return TestClient(app)


def test_writes_need_a_token_when_it_is_on():
    seen: list[dict] = []
    stored: list = []
    with make_client(Turnstile("s", cloudflare(seen)), stored) as c:
        r = c.post("/submit", json=GOOD)
        assert (r.status_code, r.json()["error"]) == (403, "challenge_failed")
        assert stored == []
        r = c.post("/submit", json=GOOD, headers={HEADER: "tok"})
        assert r.status_code == 201 and len(stored) == 1
        # The browser may send the header across origins.
        pre = c.options(
            "/submit",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": f"content-type,{HEADER.lower()}",
            },
        )
        assert pre.status_code == 200


def test_writes_work_as_before_when_it_is_off():
    stored: list = []
    with make_client(Turnstile(""), stored) as c:
        assert c.post("/submit", json=GOOD).status_code == 201
