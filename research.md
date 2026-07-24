# Meta Graph API research — Facebook Pages, Instagram, Threads

Captured 2026-06-19 from Meta's developer docs and secondary guides (see Sources).
This is the cheat-sheet for taking `meta_manager` from GATED to live: exact
endpoints, OAuth scopes, the token model, rate limits, and the precise env vars a
human must set. All three surfaces are FREE to use (no paid tier) but GATED behind
a Meta Developer app, Business verification, and App Review.

The Graph API drifts by version; everything below targets **v21.0** (our default
`META_GRAPH_VERSION`). Bump that env var when Meta deprecates it (versions live ~2y).

---

## One app, three surfaces, two hosts

| Surface   | Host                     | Node id                | Token env             |
| --------- | ------------------------ | ---------------------- | --------------------- |
| Facebook  | `graph.facebook.com`     | Page id                | `META_FB_PAGE_TOKEN`  |
| Instagram | `graph.facebook.com`     | IG-User id             | `META_IG_TOKEN`       |
| Threads   | `graph.threads.net`      | Threads user id        | `META_THREADS_TOKEN`  |

Facebook + Instagram share the same host and app. **Threads is a separate API**
(separate host, separate OAuth app config, separate token & scopes) even though
it's still "Meta". `auth.base_url(surface)` encodes the host split; it's the one
edit point if Meta moves a host.

---

## Surface 1 — Facebook Page

### Endpoints
- **Text / link post:** `POST /{page-id}/feed`  params: `message`, `link`
  -> returns `{"id": "<pageid>_<postid>"}`.
- **Photo (hosted URL):** `POST /{page-id}/photos`  params: `url`, `caption`
- **Photo (local upload):** `POST /{page-id}/photos`  multipart `source=<file>`, `caption`
  -> returns `{"id": <photo_id>, "post_id": "<pageid>_<postid>"}`.
- **Insights:** `GET /{page-id}/insights?metric=page_impressions,page_post_engagements,page_fans`

### Permissions (request in App Review)
- `pages_manage_posts` — create/edit/delete Page posts (REQUIRED to publish).
- `pages_read_engagement` — read Page content/engagement (insights, reads).
- `pages_show_list` — enumerate the Pages the user admins (to fetch the token).
- `pages_manage_metadata` — webhooks/metadata (often bundled).
- `business_management` — if managing via a Business.

### Getting a Page access token (the never-expiring one)
1. User logs in via Facebook Login, granting the scopes above -> a **short-lived
   user token** (~1h).
2. Exchange for a **long-lived user token** (~60 days):
   `GET /oauth/access_token?grant_type=fb_exchange_token&client_id={app-id}&client_secret={secret}&fb_exchange_token={short}`
3. With the long-lived USER token, call `GET /me/accounts` -> each Page entry
   includes an `access_token`. **A Page token derived from a long-lived user token
   never expires** (as long as the user keeps the grant and the password is
   unchanged). That is the value to put in `META_FB_PAGE_TOKEN`.
4. Debug any token at `GET /debug_token?input_token=…&access_token=…` to confirm
   `expires_at: 0` (never) and the scopes/Page id.

### Go-live env
```
META_FB_PAGE_ID=<numeric page id>
META_FB_PAGE_TOKEN=<never-expiring Page token from step 3>
```

---

## Surface 2 — Instagram (Content Publishing API)

IG publishing requires an **Instagram Business or Creator account linked to a
Facebook Page**. Personal IG accounts cannot publish via API.

### The two-step container flow
1. **Create container:** `POST /{ig-user-id}/media`
   - image: `image_url=<PUBLIC URL>`, `caption`
   - reel/video: `media_type=REELS`, `video_url=<PUBLIC URL>`, `caption`
   -> returns `{"id": <creation_id>}`.
2. **(video only) poll:** `GET /{creation_id}?fields=status_code` until
   `status_code == "FINISHED"` (else `IN_PROGRESS` / `ERROR`).
3. **Publish:** `POST /{ig-user-id}/media_publish`  param `creation_id`
   -> returns `{"id": <media_id>}`.

### ⚠️ Hard constraint: publicly-hosted media only
IG does **not** accept a local file upload on `/media`. `image_url`/`video_url`
must be a URL Meta's servers can fetch over the public internet. Resumable upload
exists only for video, via a *different* host (`rupload.facebook.com`), and is
more involved. **So `--media /local/path.png` cannot post to IG.** A caller
(marketing_manager) must first host the asset (S3 / Cloudflare R2 / any public
CDN / a temp uploader) and pass that URL. `instagram.post()` raises a clear
`MetaError` if handed a local path. This is the single biggest IG gotcha.

### Permissions
- `instagram_basic` (a.k.a. `instagram_business_basic`)
- `instagram_content_publish` (a.k.a. `instagram_business_content_publish`)
- `pages_read_engagement` (the linked Page).

### Tokens & ids
- IG uses the linked Page's long-lived token, or an IG-User token from the same
  long-lived-user exchange as Facebook. Same 60-day longevity rules.
- Get the IG-User id: `GET /{page-id}?fields=instagram_business_account` ->
  `instagram_business_account.id`. That id (NOT the @handle) is `META_IG_USER_ID`.

### Rate limit
~**100 API-published posts per rolling 24h** per IG account. Carousels = 1 post.

### Go-live env
```
META_IG_USER_ID=<ig business account id>
META_IG_TOKEN=<long-lived token w/ instagram_content_publish>
```

---

## Surface 3 — Threads (separate Threads API)

Host `graph.threads.net`. Same container model as IG but its own endpoints/scopes.

### Two-step flow
1. **Create container:** `POST /{threads-user-id}/threads`
   - text: `media_type=TEXT`, `text`
   - image: `media_type=IMAGE`, `image_url=<PUBLIC URL>`, `text`
   - video: `media_type=VIDEO`, `video_url=<PUBLIC URL>`, `text`
   -> `{"id": <creation_id>}`.
2. **Publish:** `POST /{threads-user-id}/threads_publish`  param `creation_id`.
   Meta recommends **waiting ~30s** between create and publish, especially for
   media (`threads.post()` settles 30s for IMAGE/VIDEO, none for TEXT).

### Permissions / scopes
- `threads_basic` — required for every Threads call.
- `threads_content_publish` — create + publish.
- `threads_manage_insights` — read metrics (`/{id}/threads_insights`).
- `threads_manage_replies` — reply management.

### Tokens & ids
- Separate OAuth flow against `threads.net`. Short-lived token -> long-lived
  (`GET /access_token?grant_type=th_exchange_token&...`), valid **60 days**,
  refreshable within the window (`grant_type=th_refresh_token`).
- The Threads user id is obtained via `GET /me?fields=id` on the Threads host.

### Limits
~**250 published posts per rolling 24h**; replies don't count. Text capped 500 chars.

### Go-live env
```
META_THREADS_USER_ID=<threads user id>
META_THREADS_TOKEN=<long-lived token w/ threads_content_publish>
```

---

## App setup & review (applies to all three)

1. Create an app at developers.facebook.com (type "Business").
2. Add the products: **Facebook Login**, **Instagram (Graph API / Content
   Publishing)**, and **Threads API** as needed.
3. **Business verification** of the owning Business (legal docs) — required before
   most permissions leave Development mode.
4. **App Review**: request each scope above with a use-case writeup + a screencast
   demonstrating the flow. In *Development* mode you can already publish to Pages /
   IG / Threads **you own / are an admin/tester of** without full review — enough to
   smoke-test live before going public. Review is needed to act on *other* users'
   assets.
5. Tokens are free; there is **no paid tier** for Graph publishing. The gate is
   review + verification, not money.

---

## Scraping reality (do NOT fake it)

The Graph API reads **only nodes you own/admin** — your Pages, your linked IG
account, your Threads profile. There is **no API to read a competitor's** posts,
followers, or engagement; Meta deprecated public-Page reads years ago. Any
"competitor analytics" offering is either a privileged Meta Marketing Partner or
is browser-scraping.

`insights.scrape_competitor()` is therefore a **clearly-marked stub** (raises
`NotImplementedError`) that points at the browser-driven fallback, mirroring
`edit_suite/atoms.py`:
- Pull `facebook.com` / `instagram.com` / `threads.net` cookies via the
  `chrome_auth` sibling, then fetch the public profile/feed; OR
- Drive the GUI with `~/claude/computer_control/` (keyboard nav — browser web
  content is not clickable by coordinate in this harness).

Both approaches **violate Meta's ToS** for automated collection and risk account
action. Keep volume low, scrape only public data, never run unattended fan-out.
Own-account insights via the Graph API (implemented in `insights.py`) is the safe
lane.

---

## Sources
- Meta for Developers — Pages API, Getting Started: developers.facebook.com/docs/pages-api/getting-started/
- Meta for Developers — Instagram Platform, Content Publishing: developers.facebook.com/docs/instagram-platform/content-publishing/
- Meta for Developers — Threads API (graph.threads.net) docs + Postproxy "How to post to Threads via API" (2026)
- Elfsight "Instagram Graph API Complete Developer Guide for 2026"
- Brightdata / Apify / DEV.to write-ups on Facebook scraping limits & ToS (2026) — for the scraping-reality section
