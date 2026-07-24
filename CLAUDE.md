# meta_manager — agent operating notes

Agent-only delta. User-facing docs (commands, going-live, architecture) live in
`README.md`; setup/scopes/token research in `research.md`. Don't restate them here.

## What this is
Gated leaf of the marketing toolkit. ONE package, THREE Meta surfaces
(facebook/instagram/threads) — the `social_publisher` registry maps all three keys
to module `meta_manager`. Real Graph API HTTP coded from docs; each surface SKIPS
until its env creds are set.

## Design standards
- Files ≤200 lines, one focus each. `from __future__ import annotations` at the
  top of every `.py` (Python 3.9 on this Mac — keep `X | None` un-evaluated).
- HTTP via `requests` only. API errors -> `MetaError("… HTTP {code}: {body[:300]}")`
  via `auth.check()`.
- Per-surface poster signature is fixed: `post(creds, text, media=, link=) ->
  (object_id, web_url)`. `__main__._POSTERS` dispatches on surface; keep it in sync
  if a surface module is added/renamed.
- `auth.have_creds(surface)` is the ONLY gate. Never prompt; env vars only.
- Host split lives solely in `auth.Creds.base_url()` (Threads = graph.threads.net,
  FB/IG = graph.facebook.com). One edit point if Meta moves a host.

## The --surface contract (important)
The fan-out passes identical args to all three rows and does NOT pass `--surface`,
so the generic registry call defaults to facebook (or `META_DEFAULT_SURFACE`).
`__main__._run_post` re-implements `contract.run_post` only to thread `--surface`
into `_do_post(post, dry_run, surface)`; `PostResult.platform` MUST equal the
surface. Don't route `post` back through `contract.run_post` (it can't pass surface).

## Run & test (this dir and below)
```bash
PYTHONPATH=/Users/marknadon/claude /usr/bin/python3 -m pytest ~/claude/meta_manager/tests/ -q
PYTHONPATH=/Users/marknadon/claude /usr/bin/python3 -m meta_manager post --text hi --dry-run --json   # [skip]
PYTHONPATH=/Users/marknadon/claude /usr/bin/python3 -m meta_manager post --surface instagram --text hi --json
PYTHONPATH=/Users/marknadon/claude /usr/bin/python3 -m social_publisher post --to facebook,instagram,threads --text hi --dry-run
```
`/usr/bin/python3` (system 3.9) has `pytest` + `requests`. Use `PYTHONPATH=~/claude`
so both `meta_manager` and the sibling `social_publisher` resolve.

## Testing standards
- Offline always: mock `requests.post`/`requests.get` (and `time.sleep` for IG
  polling / Threads settle). No network, no real creds.
- Cover per-surface request shape (URL + params), IG container two-step + video
  poll, the IG/Threads local-path rejection, skip-without-creds, dry-run skip, and
  surface dispatch. A regression gets a test that failed before the fix.

## Going live (creds)
See README §4 / research.md for the exact env vars and how to obtain each token.
No paid tier — gated by Meta app + Business verification + App Review. In Dev mode
you can publish to Pages/IG/Threads you admin without full review (good for a live
smoke test).

## Boundaries / gotchas
- IG + Threads need a PUBLICLY-HOSTED media URL — local paths raise `MetaError`.
  Don't "fix" that by silently uploading; hosting is the caller's job.
- Competitor scraping is NOT in the Graph API. `insights.scrape_competitor` is a
  deliberate `NotImplementedError` stub pointing at `chrome_auth` +
  `computer_control` (ToS-risky). Never fake competitor data.
- Do NOT edit `social_publisher` — its registry already has the three rows.
