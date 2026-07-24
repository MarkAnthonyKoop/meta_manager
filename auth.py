"""Resolve Meta Graph API credentials per surface (facebook/instagram/threads).

One package, three surfaces, three sets of env vars. We never prompt — creds
come from the environment only, and `have_creds(surface)` gates every network
path so an unconfigured surface cleanly *skips* (the post contract) rather than
crashing.

Env vars (set the ones for the surface(s) you want live):

    # Facebook Page
    META_FB_PAGE_ID        the numeric Page id
    META_FB_PAGE_TOKEN     a Page access token (ideally never-expiring; see research.md)

    # Instagram (Business/Creator account linked to a FB Page)
    META_IG_USER_ID        the IG-User id (NOT the @handle)
    META_IG_TOKEN          access token with instagram_content_publish

    # Threads (separate Threads API, separate token)
    META_THREADS_USER_ID   the Threads user id
    META_THREADS_TOKEN     access token with threads_content_publish

    # Shared
    META_GRAPH_VERSION     Graph API version, default v21.0
    META_DEFAULT_SURFACE   facebook|instagram|threads, default facebook

Facebook + Instagram both live on graph.facebook.com; Threads has its own host
graph.threads.net. `base_url(surface)` returns the right versioned base.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import requests

SURFACES = ("facebook", "instagram", "threads")
DEFAULT_VERSION = "v21.0"

FB_HOST = "https://graph.facebook.com"
THREADS_HOST = "https://graph.threads.net"

# Which env vars each surface needs to go live.
_CREDS = {
    "facebook": ("META_FB_PAGE_ID", "META_FB_PAGE_TOKEN"),
    "instagram": ("META_IG_USER_ID", "META_IG_TOKEN"),
    "threads": ("META_THREADS_USER_ID", "META_THREADS_TOKEN"),
}


class MetaError(RuntimeError):
    """Raised on Graph API errors: ``HTTP {code}: {body[:300]}``."""


@dataclass(frozen=True)
class Creds:
    surface: str
    user_id: str   # page-id / ig-user-id / threads-user-id
    token: str
    version: str

    def base_url(self) -> str:
        host = THREADS_HOST if self.surface == "threads" else FB_HOST
        return f"{host}/{self.version}"

    def node(self, edge: str) -> str:
        """Full URL for an edge on this surface's node, e.g. '/feed'."""
        return f"{self.base_url()}/{self.user_id}/{edge.lstrip('/')}"

    def params(self, extra: dict | None = None) -> dict:
        p = {"access_token": self.token}
        if extra:
            p.update({k: v for k, v in extra.items() if v is not None})
        return p


def graph_version() -> str:
    return os.environ.get("META_GRAPH_VERSION", DEFAULT_VERSION)


def default_surface() -> str:
    # When social_publisher fans out, it can't pass --surface (the post contract
    # is identical for every platform), so it exports the registry key it invoked
    # us as. Honor that first (so `--to instagram,threads` hits the right surface),
    # then the user's META_DEFAULT_SURFACE, then facebook.
    for env in ("SOCIAL_PUBLISHER_PLATFORM", "META_DEFAULT_SURFACE"):
        s = os.environ.get(env, "").strip().lower()
        if s in SURFACES:
            return s
    return "facebook"


def have_creds(surface: str) -> bool:
    """True iff both env vars for `surface` are set."""
    names = _CREDS.get(surface)
    if not names:
        return False
    return all(os.environ.get(n) for n in names)


def resolve(surface: str) -> Creds:
    """Build Creds for `surface` from env. Raises MetaError if missing."""
    surface = surface.strip().lower()
    names = _CREDS.get(surface)
    if not names:
        raise MetaError(f"unknown surface {surface!r}; one of {SURFACES}")
    uid_var, tok_var = names
    uid = os.environ.get(uid_var)
    tok = os.environ.get(tok_var)
    if not uid or not tok:
        raise MetaError(
            f"Missing creds for {surface}: set {uid_var} and {tok_var} "
            f"(see meta_manager/research.md to obtain them)."
        )
    return Creds(surface=surface, user_id=uid, token=tok, version=graph_version())


def check(r: requests.Response, what: str) -> dict:
    """Raise MetaError on non-2xx, else return parsed JSON."""
    if not (200 <= r.status_code < 300):
        raise MetaError(f"{what} HTTP {r.status_code}: {r.text[:300]}")
    return r.json()
