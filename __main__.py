"""meta_manager CLI. `python3 -m meta_manager <subcommand>`.

    post      — the social_publisher contract entry point (fan-out target).
                --surface {facebook,instagram,threads} chooses the Meta surface;
                defaults to META_DEFAULT_SURFACE or "facebook".
    insights  — read own-surface metrics (--surface).
    whoami    — show which surfaces have creds configured.

The fan-out (social_publisher) calls `python3 -m meta_manager post --json ...`
for the facebook/instagram/threads registry rows, all the SAME module and the
SAME args — it does NOT pass --surface. So the generic registry call defaults to
facebook. To drive Instagram/Threads, call this module directly with --surface
(e.g. `... post --surface instagram ...`) or via marketing_manager. Whatever
surface is chosen, the PostResult's `platform` reflects it.
"""
from __future__ import annotations

import argparse
import json
import sys

from social_publisher.contract import add_post_args, emit, post_from_args
from social_publisher.model import Post, PostResult

from . import auth, facebook, instagram, insights, threads
from .auth import SURFACES

# Each surface's poster: (creds, text, media=, link=) -> (object_id, web_url).
_POSTERS = {
    "facebook": facebook.post,
    "instagram": instagram.post,
    "threads": threads.post,
}


def _do_post(post: Post, dry_run: bool, surface: str) -> PostResult:
    """Dispatch one Post to the chosen Meta surface. platform == surface."""
    if not auth.have_creds(surface):
        uid, tok = auth._CREDS[surface]
        return PostResult.skip(surface, f"no {uid}/{tok} configured")
    if dry_run:
        n = len(post.media)
        return PostResult.skip(
            surface, f"dry-run: would post {len(post.text)} chars, {n} media")
    creds = auth.resolve(surface)
    obj_id, url = _POSTERS[surface](creds, post.text, media=post.media, link=post.link)
    return PostResult.ok_result(surface, obj_id, url)


def _run_post(args: argparse.Namespace) -> int:
    """Like contract.run_post but threads the --surface through to _do_post."""
    surface = (getattr(args, "surface", None) or auth.default_surface()).lower()
    post = post_from_args(args)
    try:
        result = _do_post(post, bool(getattr(args, "dry_run", False)), surface)
    except Exception as e:  # noqa: BLE001 — the boundary; report, don't propagate
        result = PostResult.fail(surface, f"{type(e).__name__}: {e}")
    return emit(result, bool(getattr(args, "json", False)))


def _cmd_insights(args: argparse.Namespace) -> int:
    surface = (args.surface or auth.default_surface()).lower()
    if not auth.have_creds(surface):
        print(f"no creds for {surface} (see whoami)", file=sys.stderr)
        return 1
    rows = insights.fetch(auth.resolve(surface))
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            print(f"{r['name']:32} {r['period']:8} {r['value']}")
    return 0


def _cmd_whoami(args: argparse.Namespace) -> int:
    any_creds = False
    for s in SURFACES:
        ok = auth.have_creds(s)
        any_creds = any_creds or ok
        mark = "configured" if ok else "missing creds"
        uid, tok = auth._CREDS[s]
        print(f"{s:10} {mark:14} ({uid}, {tok})")
    print(f"graph version: {auth.graph_version()}   default surface: "
          f"{auth.default_surface()}", file=sys.stderr)
    return 0 if any_creds else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="meta_manager")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("post", help="post to a Meta surface (contract)")
    add_post_args(sp)
    sp.add_argument("--surface", choices=SURFACES, default=None,
                    help="which Meta surface (default: META_DEFAULT_SURFACE or facebook)")
    sp.set_defaults(func=_run_post)

    sp = sub.add_parser("insights", help="read own-surface metrics")
    sp.add_argument("--surface", choices=SURFACES, default=None)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=_cmd_insights)

    sp = sub.add_parser("whoami", help="show which surfaces have creds")
    sp.set_defaults(func=_cmd_whoami)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
