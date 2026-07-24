# meta_manager

One package, **three Meta surfaces** — Facebook Pages, Instagram, and Threads —
behind the Meta Graph API. It's a **gated** leaf of the marketing toolkit:
`social_publisher`'s registry maps `facebook`, `instagram`, AND `threads` all to
module `meta_manager`, so the fan-out (`social_publisher post --to facebook,
instagram,threads …`) dispatches into this one package. The real HTTP paths are
coded from Meta's docs, but each surface **skips** cleanly until its env-var creds
are set — nothing crashes when a surface is unconfigured.

Full setup/scopes/token research: [`research.md`](./research.md).

## 1. Theory of operation

Each surface is a small module exposing `post(creds, text, media=, link=) ->
(object_id, web_url)`:

- **`facebook.py`** — `POST /{page-id}/feed` (text/link) or `/{page-id}/photos`
  (image; local file upload *is* supported here).
- **`instagram.py`** — the two-step **container** flow: `POST /{ig-user-id}/media`
  -> (poll `status_code` for video) -> `POST /{ig-user-id}/media_publish`. IG needs
  a **publicly-hosted media URL**, never a local path (see §4).
- **`threads.py`** — Threads' own two-step flow on `graph.threads.net`: `POST
  /{id}/threads` -> `POST /{id}/threads_publish`, with a ~30s settle for media.
- **`insights.py`** — own-surface metric reads, plus an honest competitor-scrape
  stub pointing at the browser fallback.

`auth.py` resolves per-surface creds from env and builds the versioned base URL
(FB/IG on `graph.facebook.com`, Threads on `graph.threads.net`). `have_creds(surface)`
gates every network path. Errors raise `MetaError` as `HTTP {code}: {body[:300]}`.

### Surface selection (the fan-out subtlety)
`social_publisher`'s three registry rows all shell out to the SAME command with
the SAME args and do **not** pass `--surface`. So:

- The generic registry call **defaults to `facebook`** (or `META_DEFAULT_SURFACE`).
- To drive Instagram or Threads, call this module **directly** with `--surface`,
  or route through `marketing_manager`:
  `python3 -m meta_manager post --surface instagram --text … --media <URL>`.

Whatever surface is chosen, the emitted `PostResult.platform` reflects it.

## 2. Commands

All run as `python3 -m meta_manager <cmd>` (with `PYTHONPATH=~/claude`).

| Command | What it does |
| --- | --- |
| `post` | The `social_publisher` post contract. Flags: standard `--text/--text-file/--media/--link/--title/--tag/--dry-run/--json` **plus `--surface {facebook,instagram,threads}`** (default `META_DEFAULT_SURFACE` or `facebook`). Emits one `PostResult` JSON line; `--dry-run` never touches the network; no creds -> `skipped`. |
| `insights` | Read own-surface metrics for `--surface`. `--json` for raw rows. |
| `whoami` | Show which of the three surfaces have creds configured (no network). |

Read/monitor: `insights fetch` covers own-account metrics. Competitor monitoring
is **not available via the API** — `insights.scrape_competitor()` is a documented
stub pointing at `chrome_auth` + `computer_control` (see `research.md` §scraping).

## 3. Architecture

```
meta_manager/
  __init__.py     thin re-exports + __version__
  __main__.py     argparse CLI; --surface dispatch; contract glue
  auth.py         per-surface cred resolution, Creds, host/version base url, MetaError
  facebook.py     Page feed + photos
  instagram.py    container -> (poll) -> media_publish
  threads.py      container -> (settle) -> threads_publish
  insights.py     own-surface reads + honest competitor-scrape stub
  pyproject.toml  dep: requests
  install.sh      pip install -e . (copied from bluesky_manager)
  tests/          offline; requests mocked
  research.md     setup, scopes, tokens, rate limits, env vars, scraping reality
```

Files ≤200 lines, one focus each; every `.py` starts with
`from __future__ import annotations` (this Mac runs Python 3.9).

## 4. Going live (what Mark must do)

Per surface, set the env vars below (details + how to obtain each token in
`research.md`). The Graph API is **free**; the gate is a Meta Developer app +
Business verification + App Review, not money.

```bash
# Facebook Page
export META_FB_PAGE_ID=...          META_FB_PAGE_TOKEN=...     # pages_manage_posts, pages_read_engagement
# Instagram (Business/Creator linked to a FB Page)
export META_IG_USER_ID=...          META_IG_TOKEN=...          # instagram_basic, instagram_content_publish
# Threads (separate Threads API app/token)
export META_THREADS_USER_ID=...     META_THREADS_TOKEN=...     # threads_basic, threads_content_publish
# Shared (optional)
export META_GRAPH_VERSION=v21.0     META_DEFAULT_SURFACE=facebook
```

**Instagram/Threads media constraint:** images/videos must be a publicly-hosted
URL (Meta fetches it server-side); a local path raises `MetaError`. Host the asset
(S3/R2/CDN) first and pass the URL via `--media https://…`.

### Status
- **v0.1.0**, built 2026-06-19. Gated; all three surfaces scaffolded with real
  HTTP coded from docs, skipping until creds set.
- Tests: `PYTHONPATH=~/claude /usr/bin/python3 -m pytest meta_manager/tests/ -q`
  → 24 passed (offline).
- Verified: `meta_manager post --dry-run --json` and the `social_publisher`
  fan-out both emit clean `[skip]` lines.
- Not under git yet (flat sibling under `~/claude/`).

### Next steps
- Wire the browser-driven competitor scraper (`insights.scrape_competitor`) once
  scheduled — `chrome_auth` + `computer_control`.
- Multi-photo (carousel) for FB/IG via child containers.
- A `media-host` helper (or marketing_manager hook) to publish local assets to a
  public URL so IG/Threads can consume them.
