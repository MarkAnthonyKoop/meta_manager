"""Read metrics for YOUR OWN Meta surfaces — and an honest stub for the rest.

The Graph API only exposes insights for nodes YOU control (a Page you admin, an
IG account you own, your Threads profile). There is **no API to read a
competitor's** posts, followers, or engagement — Meta deprecated public Page
reads years ago. Anyone selling "competitor analytics" is either a Meta
Marketing Partner with privileged access or is browser-scraping. We don't fake
it: `scrape_competitor()` is a clearly-marked stub that points at the
browser-driven fallback (the `chrome_auth` + `computer_control` siblings),
mirroring edit_suite/atoms.py.

Own-surface reads implemented here:
  - Facebook Page:  GET /{page-id}/insights?metric=...
  - Instagram:      GET /{ig-user-id}/insights?metric=...&period=day
  - Threads:        GET /{threads-user-id}/threads_insights?metric=...

Each returns a flat list of {name, period, value} dicts.
"""
from __future__ import annotations

import requests

from .auth import Creds, MetaError, check

# Sensible default metric sets per surface (callers may override).
FB_METRICS = "page_impressions,page_post_engagements,page_fans"
IG_METRICS = "impressions,reach,profile_views,follower_count"
THREADS_METRICS = "views,likes,replies,reposts,quotes,followers_count"


def _flatten(payload: dict) -> list[dict]:
    rows = []
    for item in payload.get("data", []):
        values = item.get("values") or item.get("total_value")
        if isinstance(values, list):
            val = values[-1].get("value") if values else None
        elif isinstance(values, dict):
            val = values.get("value")
        else:
            val = item.get("value")
        rows.append({
            "name": item.get("name", ""),
            "period": item.get("period", ""),
            "value": val,
        })
    return rows


def page_insights(creds: Creds, metric: str = FB_METRICS,
                  timeout: float = 20.0) -> list[dict]:
    r = requests.get(creds.node("insights"),
                     params=creds.params({"metric": metric}), timeout=timeout)
    return _flatten(check(r, "fb/insights"))


def ig_insights(creds: Creds, metric: str = IG_METRICS, period: str = "day",
                timeout: float = 20.0) -> list[dict]:
    r = requests.get(creds.node("insights"),
                     params=creds.params({"metric": metric, "period": period}),
                     timeout=timeout)
    return _flatten(check(r, "ig/insights"))


def threads_insights(creds: Creds, metric: str = THREADS_METRICS,
                     timeout: float = 20.0) -> list[dict]:
    r = requests.get(creds.node("threads_insights"),
                     params=creds.params({"metric": metric}), timeout=timeout)
    return _flatten(check(r, "threads/insights"))


def fetch(creds: Creds) -> list[dict]:
    """Read own-surface insights, dispatching by creds.surface."""
    if creds.surface == "facebook":
        return page_insights(creds)
    if creds.surface == "instagram":
        return ig_insights(creds)
    if creds.surface == "threads":
        return threads_insights(creds)
    raise MetaError(f"no insights path for surface {creds.surface!r}")


def scrape_competitor(handle: str, surface: str = "facebook") -> list[dict]:
    """STUB — competitor data is not available via the Graph API.

    The Graph API can only read nodes you own. To monitor a competitor's public
    Facebook/Instagram/Threads presence you must drive a logged-in browser:

      - Pull cookies for facebook.com / instagram.com / threads.net via the
        `chrome_auth` sibling, then fetch their public profile/feed; OR
      - Drive the GUI with `~/claude/computer_control/` (keyboard nav; web
        content isn't clickable by coordinate — see that toolkit's README).

    Both approaches violate Meta's Terms of Service for automated collection and
    risk account action; keep volume low, scrape only public data, and never run
    unattended. This is the same boundary pattern as edit_suite/atoms.py: wire
    the real browser path here when that work is scheduled.
    """
    raise NotImplementedError(
        f"competitor scraping ({surface}:{handle}) needs the browser-driven "
        "fallback (chrome_auth + computer_control). The Graph API cannot read "
        "pages/accounts you don't own. See meta_manager/research.md §scraping."
    )
