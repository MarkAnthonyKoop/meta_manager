"""meta_manager — one package for THREE Meta surfaces via the Graph API.

Facebook Pages, Instagram, and Threads all route through here: social_publisher's
registry maps `facebook`, `instagram`, AND `threads` -> module `meta_manager`.
A GATED leaf of the marketing toolkit — the real HTTP paths are coded from
Meta's docs, but each surface SKIPS until its env-var creds are set
(`have_creds(surface)`), so the fan-out never crashes on an unconfigured surface.

    from meta_manager import auth, facebook, instagram, threads, insights
    if auth.have_creds("facebook"):
        c = auth.resolve("facebook")
        facebook.post(c, "hello world", link="https://example.com")

Because the fan-out passes the same args to all three rows, the surface is
chosen by `post --surface {facebook,instagram,threads}` (default from
META_DEFAULT_SURFACE or "facebook"). See __main__.py and research.md.
"""
from __future__ import annotations

from . import facebook, instagram, threads, insights
from .auth import Creds, MetaError, default_surface, have_creds, resolve

__all__ = [
    "Creds",
    "MetaError",
    "have_creds",
    "resolve",
    "default_surface",
    "facebook",
    "instagram",
    "threads",
    "insights",
]
__version__ = "0.1.0"
