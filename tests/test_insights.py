"""Insights flattening, surface dispatch, and the competitor-scrape stub. Offline."""
from __future__ import annotations

import pytest

from meta_manager import insights
from meta_manager.auth import Creds, MetaError


class FakeResp:
    def __init__(self, payload, status=200):
        self._payload, self.status_code, self.text = payload, status, str(payload)

    def json(self):
        return self._payload


def _creds(surface):
    return Creds(surface, "42", "TOK", "v21.0")


def test_flatten_takes_last_value():
    payload = {"data": [{"name": "reach", "period": "day",
                         "values": [{"value": 1}, {"value": 9}]}]}
    rows = insights._flatten(payload)
    assert rows == [{"name": "reach", "period": "day", "value": 9}]


def test_fetch_facebook_hits_insights_edge(monkeypatch):
    seen = {}

    def fake_get(url, params=None, timeout=None, **kw):
        seen["url"], seen["params"] = url, params
        return FakeResp({"data": [{"name": "page_fans", "values": [{"value": 7}]}]})

    monkeypatch.setattr(insights.requests, "get", fake_get)
    rows = insights.fetch(_creds("facebook"))
    assert seen["url"].endswith("/42/insights")
    assert "metric" in seen["params"] and rows[0]["value"] == 7


def test_fetch_instagram_passes_period(monkeypatch):
    seen = {}

    def fake_get(url, params=None, timeout=None, **kw):
        seen["params"] = params
        return FakeResp({"data": []})

    monkeypatch.setattr(insights.requests, "get", fake_get)
    insights.fetch(_creds("instagram"))
    assert seen["params"].get("period") == "day"


def test_fetch_threads_uses_threads_insights_edge(monkeypatch):
    seen = {}

    def fake_get(url, params=None, timeout=None, **kw):
        seen["url"] = url
        return FakeResp({"data": []})

    monkeypatch.setattr(insights.requests, "get", fake_get)
    insights.fetch(_creds("threads"))
    assert seen["url"].endswith("/42/threads_insights")


def test_error_status_raises_metaerror(monkeypatch):
    def fake_get(url, params=None, timeout=None, **kw):
        return FakeResp({"error": "bad"}, status=400)

    monkeypatch.setattr(insights.requests, "get", fake_get)
    with pytest.raises(MetaError) as e:
        insights.fetch(_creds("facebook"))
    assert "HTTP 400" in str(e.value)


def test_scrape_competitor_is_honest_stub():
    with pytest.raises(NotImplementedError) as e:
        insights.scrape_competitor("rival", surface="instagram")
    msg = str(e.value)
    assert "chrome_auth" in msg and "computer_control" in msg
