"""Publish to Threads via its own two-step container flow (graph.threads.net).

  Step 1  POST /{threads-user-id}/threads          -> {"id": creation_id}
            params: media_type=TEXT|IMAGE|VIDEO, text, image_url|video_url
  Step 2  POST /{threads-user-id}/threads_publish  -> {"id": thread_id}
            params: creation_id

Threads is a SEPARATE API surface from FB/IG: different host (graph.threads.net),
different token (threads_basic + threads_content_publish), different user id.
Like Instagram, image/video posts need a PUBLICLY-HOSTED URL. Text-only posts
do not. Meta recommends waiting ~30s between create and publish, especially for
video; for text it's usually instant, but we expose a short settle for media.

Rate limit: ~250 published posts / 24h. Text capped at 500 chars.

Returns (thread_id, web_url). We can't derive the human /@user/post/<code>
permalink from the id alone, so web_url is the threads.net user URL fallback.
"""
from __future__ import annotations

import time

import requests

from .auth import Creds, check

MEDIA_SETTLE_SECONDS = 30.0


def create_container(creds: Creds, text: str, image_url: str | None = None,
                     video_url: str | None = None, timeout: float = 30.0) -> str:
    """Create a Threads container; returns its creation_id."""
    if video_url:
        media_type = "VIDEO"
    elif image_url:
        media_type = "IMAGE"
    else:
        media_type = "TEXT"
    extra = {
        "media_type": media_type,
        "text": text or None,
        "image_url": image_url,
        "video_url": video_url,
    }
    r = requests.post(creds.node("threads"), data=creds.params(extra), timeout=timeout)
    return check(r, "threads")["id"], media_type


def publish_container(creds: Creds, creation_id: str,
                      timeout: float = 30.0) -> tuple[str, str]:
    """Publish a Threads container; returns (thread_id, web_url)."""
    r = requests.post(
        creds.node("threads_publish"),
        data=creds.params({"creation_id": creation_id}),
        timeout=timeout,
    )
    tid = check(r, "threads_publish")["id"]
    return tid, f"https://www.threads.net/t/{tid}"


def post(creds: Creds, text: str, media: list[str] | None = None,
         link: str | None = None, sleep=time.sleep) -> tuple[str, str]:
    """Full Threads publish: container -> (settle for media) -> threads_publish.

    A media item, if present, MUST be a public http(s) URL (Threads fetches it).
    """
    media = media or []
    image_url = video_url = None
    if media:
        url = media[0]
        if not url.startswith(("http://", "https://")):
            from .auth import MetaError
            raise MetaError(
                "Threads media must be a PUBLICLY-HOSTED URL, not a local path "
                f"({url!r}). Host the asset first and pass its URL."
            )
        if url.lower().endswith((".mp4", ".mov")):
            video_url = url
        else:
            image_url = url
    cid, media_type = create_container(creds, text, image_url=image_url,
                                       video_url=video_url)
    if media_type != "TEXT":
        sleep(MEDIA_SETTLE_SECONDS)
    return publish_container(creds, cid)
