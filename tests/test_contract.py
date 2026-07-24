"""Post-contract behavior: skip without creds, dry-run skip, surface dispatch.

All offline — no surface is configured, and dry-run never touches `requests`.
"""
from __future__ import annotations

import argparse

from social_publisher.contract import add_post_args, post_from_args

from meta_manager import __main__ as cli
from meta_manager import auth


def _args(argv):
    p = argparse.ArgumentParser()
    add_post_args(p)
    return p.parse_args(argv)


def test_skip_without_creds_reports_surface_platform(monkeypatch):
    monkeypatch.setattr(auth, "have_creds", lambda s: False)
    res = cli._do_post(post_from_args(_args(["--text", "hi"])), False, "instagram")
    assert res.skipped and res.platform == "instagram"
    assert "META_IG_USER_ID" in res.error


def test_dry_run_skips_even_with_creds(monkeypatch):
    monkeypatch.setattr(auth, "have_creds", lambda s: True)
    res = cli._do_post(post_from_args(_args(["--text", "hi", "--media", "/a.png"])),
                       True, "facebook")
    assert res.skipped and "dry-run" in res.error and res.platform == "facebook"


def test_surface_dispatch_calls_right_poster(monkeypatch):
    monkeypatch.setattr(auth, "have_creds", lambda s: True)
    monkeypatch.setattr(auth, "resolve", lambda s: ("CREDS", s))
    calls = {}

    def fake_poster(name):
        def _p(creds, text, media=None, link=None):
            calls["name"] = name
            return (f"{name}_id", f"https://x/{name}")
        return _p

    monkeypatch.setitem(cli._POSTERS, "threads", fake_poster("threads"))
    res = cli._do_post(post_from_args(_args(["--text", "hi"])), False, "threads")
    assert calls["name"] == "threads"
    assert res.ok and res.platform == "threads" and res.id == "threads_id"


def test_default_surface_is_facebook_when_unset(monkeypatch):
    monkeypatch.delenv("META_DEFAULT_SURFACE", raising=False)
    assert auth.default_surface() == "facebook"


def test_default_surface_from_env(monkeypatch):
    monkeypatch.setenv("META_DEFAULT_SURFACE", "instagram")
    assert auth.default_surface() == "instagram"


def test_cli_post_emits_json_skip_default_facebook(monkeypatch, capsys):
    monkeypatch.setattr(auth, "have_creds", lambda s: False)
    monkeypatch.delenv("META_DEFAULT_SURFACE", raising=False)
    rc = cli.main(["post", "--text", "hi", "--json"])
    out = capsys.readouterr().out.strip()
    assert rc == 0 and '"platform": "facebook"' in out and '"skipped": true' in out


def test_cli_post_surface_flag_overrides(monkeypatch, capsys):
    monkeypatch.setattr(auth, "have_creds", lambda s: False)
    rc = cli.main(["post", "--text", "hi", "--surface", "threads", "--json"])
    out = capsys.readouterr().out.strip()
    assert rc == 0 and '"platform": "threads"' in out and '"skipped": true' in out
