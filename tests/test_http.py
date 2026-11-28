import httpx

from data_pipeline.http import PoliteClient


def test_retries_busy_server_then_caches(tmp_path, monkeypatch):
    monkeypatch.setattr("data_pipeline.http.time.sleep", lambda s: None)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        assert request.headers["User-Agent"].startswith("ShotSpot/")
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"ok": True})

    client = PoliteClient(
        min_interval_s=0, cache_dir=tmp_path, transport=httpx.MockTransport(handler)
    )
    assert client.get_json("https://example.org/a", params={"q": 1}) == {"ok": True}
    assert calls["n"] == 2
    # second call is served from the disk cache
    assert client.get_json("https://example.org/a", params={"q": 1}) == {"ok": True}
    assert calls["n"] == 2


def test_long_retry_after_stops_with_clear_message(tmp_path):
    import pytest

    from data_pipeline.http import RateLimitedError

    transport = httpx.MockTransport(lambda r: httpx.Response(429, headers={"Retry-After": "1000"}))
    client = PoliteClient(min_interval_s=0, cache_dir=tmp_path, transport=transport)
    with pytest.raises(RateLimitedError, match="17 minutes"):
        client.get_json("https://example.org/b")
