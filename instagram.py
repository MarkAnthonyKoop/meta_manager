"""Publish to Instagram via the two-step container flow (Content Publishing API).

  Step 1  POST /{ig-user-id}/media          -> {"id": creation_id}
            params: image_url | video_url (media_type=REELS), caption
  Step 2  POST /{ig-user-id}/media_publish  -> {"id": media_id}
            params: creation_id
  (Video) GET  /{creation_id}?fields=status_code  -> poll until FINISHED

IMPORTANT CONSTRAINT: Instagram does NOT accept a local file upload here. The
image/video MUST be a PUBLICLY-HOSTED URL that Meta's servers can fetch. So a
caller (e.g. marketing_manager) must upload the asset somewhere public first
(S3/R2/a CDN/a temporary host) and pass that URL — local `--media /path.png`
won't work for IG. We surface a clear MetaError in that case.

Requires: instagram_content_publish (+ instagram_basic), an IG Business/Creator
account linked to a Facebook Page. Rate limit: ~100 published posts / 24h.

Returns (media_id, web_url). We can't cheaply derive the /p/<shortcode>/ slug,
so web_url is the profile-ish permalink we can construct from the media id where
available; otherwise the IG user node URL.
"""
from __future__ import annotations

import time

import requests

from .auth import Creds, MetaError, check

POLL_INTERVAL = 5.0
POLL_MAX = 60.0


def create_container(creds: Creds, image_url: str | None = None,
                     video_url: str | None = None, caption: str | None = None,
                     timeout: float = 30.0) -> str:
    """Create a media container; returns its creation_id."""
    if not (image_url or video_url):
        raise MetaError("Instagram needs a publicly-hosted image_url or video_url")
    extra: dict = {"caption": caption or None}
    if video_url:
        extra["media_type"] = "REELS"
        extra["video_url"] = video_url
    else:
        extra["image_url"] = image_url
    r = requests.post(creds.node("media"), data=creds.params(extra), timeout=timeout)
    return check(r, "ig/media")["id"]


def container_status(creds: Creds, creation_id: str, timeout: float = 20.0) -> str:
    """Return the container's status_code (e.g. IN_PROGRESS, FINISHED, ERROR)."""
    url = f"{creds.base_url()}/{creation_id}"
    r = requests.get(url, params=creds.params({"fields": "status_code"}), timeout=timeout)
    return check(r, "ig/status").get("status_code", "")


def wait_until_ready(creds: Creds, creation_id: str,
                     interval: float = POLL_INTERVAL, deadline: float = POLL_MAX) -> None:
    """Poll a (video) container until FINISHED, or raise on ERROR/timeout."""
    waited = 0.0
    while waited < deadline:
        status = container_status(creds, creation_id)
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise MetaError(f"ig container {creation_id} failed (status ERROR)")
        time.sleep(interval)
        waited += interval
    raise MetaError(f"ig container {creation_id} not FINISHED after {deadline}s")


def publish_container(creds: Creds, creation_id: str,
                      timeout: float = 30.0) -> tuple[str, str]:
    """Publish a ready container; returns (media_id, web_url)."""
    r = requests.post(
        creds.node("media_publish"),
        data=creds.params({"creation_id": creation_id}),
        timeout=timeout,
    )
    media_id = check(r, "ig/media_publish")["id"]
    return media_id, f"https://www.instagram.com/p/{media_id}/"


def post(creds: Creds, text: str, media: list[str] | None = None,
         link: str | None = None, is_video: bool = False) -> tuple[str, str]:
    """Full IG publish: container -> (poll if video) -> media_publish.

    `media[0]` MUST be a public http(s) URL (see module docstring).
    """
    media = media or []
    if not media:
        raise MetaError("Instagram requires media (a publicly-hosted image/video URL)")
    url = media[0]
    if not url.startswith(("http://", "https://")):
        raise MetaError(
            "Instagram requires a PUBLICLY-HOSTED media URL, not a local path "
            f"({url!r}). Host the asset first (S3/CDN) and pass its URL."
        )
    video = is_video or url.lower().endswith((".mp4", ".mov"))
    cid = create_container(
        creds,
        image_url=None if video else url,
        video_url=url if video else None,
        caption=text,
    )
    if video:
        wait_until_ready(creds, cid)
    return publish_container(creds, cid)
