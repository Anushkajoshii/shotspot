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


def test_blocked_host_is_not_asked_again(tmp_path):
    import pytest

    from data_pipeline.http import RateLimitedError

    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(429, headers={"Retry-After": "600"})

    client = PoliteClient(
        min_interval_s=0, cache_dir=tmp_path, transport=httpx.MockTransport(handler)
    )
    for _ in range(3):
        with pytest.raises(RateLimitedError):
            client.get_json("https://upload.example.org/x", use_cache=False)
    assert calls["n"] == 1  # only the first request reached the server
    assert client.wait_needed("upload.example.org") > 500


def test_cut_off_json_is_asked_again_and_never_cached(tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    answers = ['{"results": {"bindings": [{"a": 1}, {', '{"results": {"bindings": []}}']
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, text=answers[min(len(calls) - 1, 1)])

    client = PoliteClient(
        min_interval_s=0, cache_dir=tmp_path, transport=httpx.MockTransport(handler)
    )
    assert client.get_json("https://query.wikidata.org/sparql", {"q": "x"}) == {
        "results": {"bindings": []}
    }
    assert len(calls) == 2
    cached = list(tmp_path.rglob("*.json"))
    assert len(cached) == 1 and "bindings" in cached[0].read_text()


def test_always_cut_off_json_fails_after_the_retries(monkeypatch):
    import json

    import pytest

    monkeypatch.setattr("time.sleep", lambda s: None)
    client = PoliteClient(
        min_interval_s=0,
        cache_dir=None,
        max_retries=2,
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text='{"cut": ')),
    )
    with pytest.raises(json.JSONDecodeError):
        client.get_json("https://query.wikidata.org/sparql")
