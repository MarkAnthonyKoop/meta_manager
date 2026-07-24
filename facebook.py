"""Post to a Facebook Page feed (text/link) or photos edge (image).

Endpoints (Graph API, graph.facebook.com/<version>):
  - Text/link:  POST /{page-id}/feed     params: message, link
  - Photo:      POST /{page-id}/photos    params: url (hosted) or source (upload), caption

Auth is a Page access token (META_FB_PAGE_TOKEN) — NOT a user token. It needs
pages_manage_posts (+ pages_read_engagement for reads). A photo post returns a
photo id and a post_id; a feed post returns an id of the form "<pageid>_<postid>".

Returns (object_id, web_url). web_url points at the permalink we can build.
"""
from __future__ import annotations

import mimetypes

import requests

from .auth import Creds, check

MAX_PHOTOS = 1  # multi-photo needs the unpublished-container dance; keep it simple


def _permalink(page_id: str, object_id: str) -> str:
    # feed ids look like "<page>_<post>"; the bare post id is the permalink tail.
    tail = object_id.split("_", 1)[-1]
    return f"https://www.facebook.com/{page_id}/posts/{tail}"


def post_feed(creds: Creds, message: str, link: str | None = None,
              timeout: float = 30.0) -> tuple[str, str]:
    """Publish a text (and optional link) post to the Page feed."""
    r = requests.post(
        creds.node("feed"),
        data=creds.params({"message": message or None, "link": link}),
        timeout=timeout,
    )
    obj = check(r, "feed")["id"]
    return obj, _permalink(creds.user_id, obj)


def post_photo_url(creds: Creds, image_url: str, caption: str | None = None,
                   timeout: float = 30.0) -> tuple[str, str]:
    """Publish a photo from a publicly-hosted URL to the Page."""
    r = requests.post(
        creds.node("photos"),
        data=creds.params({"url": image_url, "caption": caption or None}),
        timeout=timeout,
    )
    data = check(r, "photos")
    obj = data.get("post_id") or data["id"]
    return obj, _permalink(creds.user_id, obj)


def post_photo_file(creds: Creds, path: str, caption: str | None = None,
                    timeout: float = 60.0) -> tuple[str, str]:
    """Upload a local image file to the Page photos edge (multipart `source`)."""
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    with open(path, "rb") as f:
        files = {"source": (path.rsplit("/", 1)[-1], f, mime)}
        r = requests.post(
            creds.node("photos"),
            data=creds.params({"caption": caption or None}),
            files=files,
            timeout=timeout,
        )
    data = check(r, "photos")
    obj = data.get("post_id") or data["id"]
    return obj, _permalink(creds.user_id, obj)


def post(creds: Creds, text: str, media: list[str] | None = None,
         link: str | None = None) -> tuple[str, str]:
    """Dispatch: a local-file photo if media given, else a feed (text/link) post."""
    media = media or []
    if media:
        first = media[0]
        if first.startswith(("http://", "https://")):
            return post_photo_url(creds, first, caption=text)
        return post_photo_file(creds, first, caption=text)
    return post_feed(creds, text, link=link)
