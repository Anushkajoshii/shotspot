"""Thin-spot photo search (data_pipeline/mumbai_search.py, ADR-028)."""


def test_busy_commons_is_asked_again_not_read_as_no_results(monkeypatch):
    from data_pipeline import mumbai_search

    monkeypatch.setattr(mumbai_search.time, "sleep", lambda s: None)

    class Client:
        def __init__(self, replies):
            self.replies = list(replies)
            self.calls = 0

        def get_json(self, url, params=None):
            self.calls += 1
            return self.replies.pop(0)

    busy = {"error": {"code": "cirrussearch-too-busy-error"}}
    ok = {"query": {"pages": [{"pageid": 1}]}}
    c = Client([busy, ok])
    assert mumbai_search.busy_safe_query(c, {"list": "x"}) == [{"pageid": 1}]
    assert c.calls == 2
    # Another error isn't retried; a search that stays busy gives up.
    c = Client([{"error": {"code": "badvalue"}}])
    assert mumbai_search.busy_safe_query(c, {}) == [] and c.calls == 1
    c = Client([busy] * 4)
    assert mumbai_search.busy_safe_query(c, {}, tries=4) == [] and c.calls == 4
