"""Per-surface request shapes, mocking `requests`. No network.

Covers: FB feed/photo, IG two-step container flow, Threads text + media settle,
auth base-url/host selection, and the IG local-path constraint.
"""
from __future__ import annotations

import pytest

from meta_manager import facebook, instagram, threads
from meta_manager.auth import Creds, MetaError


class FakeResp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = str(payload)

    def json(self):
        return self._payload


def _fb():
    return Creds("facebook", "123", "TOK", "v21.0")


def _ig():
    return Creds("instagram", "999", "IGTOK", "v21.0")


def _th():
    return Creds("threads", "777", "THTOK", "v21.0")


# ---- auth / url shaping -----------------------------------------------------

def test_fb_ig_use_facebook_host_threads_uses_threads_host():
    assert _fb().base_url() == "https://graph.facebook.com/v21.0"
    assert _ig().base_url() == "https://graph.facebook.com/v21.0"
    assert _th().base_url() == "https://graph.threads.net/v21.0"


def test_node_builds_edge_url_and_token_param():
    c = _fb()
    assert c.node("feed") == "https://graph.facebook.com/v21.0/123/feed"
    assert c.params({"message": "hi"}) == {"access_token": "TOK", "message": "hi"}
    assert "message" not in c.params({"message": None})  # None dropped


# ---- Facebook ---------------------------------------------------------------

def test_fb_feed_post_hits_feed_with_message_and_link(monkeypatch):
    seen = {}

    def fake_post(url, data=None, timeout=None, **kw):
        seen["url"], seen["data"] = url, data
        return FakeResp({"id": "123_456"})

    monkeypatch.setattr(facebook.requests, "post", fake_post)
    obj, web = facebook.post(_fb(), "hello", link="https://e.com")
    assert seen["url"].endswith("/123/feed")
    assert seen["data"]["message"] == "hello" and seen["data"]["link"] == "https://e.com"
    assert obj == "123_456" and "facebook.com/123/posts/456" in web


def test_fb_photo_url_hits_photos_edge(monkeypatch):
    seen = {}

    def fake_post(url, data=None, timeout=None, **kw):
        seen["url"], seen["data"] = url, data
        return FakeResp({"id": "p1", "post_id": "123_789"})

    monkeypatch.setattr(facebook.requests, "post", fake_post)
    obj, web = facebook.post(_fb(), "cap", media=["https://img.com/a.png"])
    assert seen["url"].endswith("/123/photos")
    assert seen["data"]["url"] == "https://img.com/a.png" and seen["data"]["caption"] == "cap"
    assert obj == "123_789"


# ---- Instagram (two-step container flow) ------------------------------------

def test_ig_two_step_container_then_publish(monkeypatch):
    calls = []

    def fake_post(url, data=None, timeout=None, **kw):
        calls.append((url, data))
        if url.endswith("/media"):
            return FakeResp({"id": "CONTAINER42"})
        return FakeResp({"id": "MEDIA99"})  # media_publish

    monkeypatch.setattr(instagram.requests, "post", fake_post)
    media_id, web = instagram.post(_ig(), "cap", media=["https://img.com/a.jpg"])

    # step 1: create container with image_url + caption
    assert calls[0][0].endswith("/999/media")
    assert calls[0][1]["image_url"] == "https://img.com/a.jpg"
    assert calls[0][1]["caption"] == "cap"
    # step 2: publish with creation_id == the container id
    assert calls[1][0].endswith("/999/media_publish")
    assert calls[1][1]["creation_id"] == "CONTAINER42"
    assert media_id == "MEDIA99" and "instagram.com/p/MEDIA99" in web


def test_ig_video_polls_status_then_publishes(monkeypatch):
    posts, gets = [], []

    def fake_post(url, data=None, timeout=None, **kw):
        posts.append(url)
        return FakeResp({"id": "CVID" if url.endswith("/media") else "MVID"})

    def fake_get(url, params=None, timeout=None, **kw):
        gets.append(url)
        return FakeResp({"status_code": "FINISHED"})

    monkeypatch.setattr(instagram.requests, "post", fake_post)
    monkeypatch.setattr(instagram.requests, "get", fake_get)
    monkeypatch.setattr(instagram.time, "sleep", lambda s: None)
    media_id, _ = instagram.post(_ig(), "v", media=["https://c.com/v.mp4"])
    assert any("CVID" in g for g in gets)  # polled the container status
    assert media_id == "MVID"


def test_ig_rejects_local_path(monkeypatch):
    with pytest.raises(MetaError) as e:
        instagram.post(_ig(), "x", media=["/tmp/a.png"])
    assert "PUBLICLY-HOSTED" in str(e.value)


def test_ig_requires_media():
    with pytest.raises(MetaError):
        instagram.post(_ig(), "text only", media=[])


# ---- Threads ----------------------------------------------------------------

def test_threads_text_post_no_settle(monkeypatch):
    calls = []
    slept = []

    def fake_post(url, data=None, timeout=None, **kw):
        calls.append((url, data))
        if url.endswith("/threads"):
            return FakeResp({"id": "TC1"})
        return FakeResp({"id": "TPUB"})

    monkeypatch.setattr(threads.requests, "post", fake_post)
    tid, web = threads.post(_th(), "hello threads", sleep=lambda s: slept.append(s))
    assert calls[0][0].endswith("/777/threads")
    assert calls[0][1]["media_type"] == "TEXT" and calls[0][1]["text"] == "hello threads"
    assert calls[1][0].endswith("/777/threads_publish")
    assert calls[1][1]["creation_id"] == "TC1"
    assert tid == "TPUB" and "threads.net/t/TPUB" in web
    assert slept == []  # text-only: no 30s settle


def test_threads_image_post_settles(monkeypatch):
    slept = []

    def fake_post(url, data=None, timeout=None, **kw):
        return FakeResp({"id": "TC2" if url.endswith("/threads") else "TPUB2"})

    monkeypatch.setattr(threads.requests, "post", fake_post)
    threads.post(_th(), "pic", media=["https://i.com/x.png"],
                 sleep=lambda s: slept.append(s))
    assert slept == [threads.MEDIA_SETTLE_SECONDS]


def test_threads_rejects_local_path(monkeypatch):
    with pytest.raises(MetaError):
        threads.post(_th(), "x", media=["/tmp/a.png"], sleep=lambda s: None)
