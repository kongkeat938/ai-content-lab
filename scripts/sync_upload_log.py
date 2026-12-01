#!/usr/bin/env python3
"""Rebuild the upload log from the channel itself.

`content/upload_log.json` is what the daily cap counts, and it only knows about
uploads made by the scripts that call `note_upload`. Measured 2026-12-01: the log
said dharma had 1 upload in 24 h while the channel showed four (three of them from
another rail), so the cap could not see a flood -- the 2026-11-07 shape, where a
second rail pushed a channel past DAILY_CAP.

The channel's own uploads playlist is the only source that cannot drift, so this
adds every live `publishedAt` the log is missing. It is additive on purpose:

  * it never deletes a stamp, so an API hiccup cannot erase evidence of a post;
  * it refuses when the token's channel is not the channel the key names, because
    attributing uploads to the wrong channel is how the cap lied before;
  * it prunes only stamps older than the 48 h window, which the cap cannot use.

    python3 scripts/sync_upload_log.py                 # report only
    python3 scripts/sync_upload_log.py --apply         # write the log
    python3 scripts/sync_upload_log.py --slug dharma --apply
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import publish_shorts as PS  # noqa: E402

UPLOAD_LOG = PS.UPLOAD_LOG
WINDOW_H = 48


def _parse(ts) -> dt.datetime:
    return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def merge_stamps(existing: list[str], live: list[str], window_h: int = WINDOW_H,
                 now: dt.datetime | None = None) -> tuple[list[str], list[str]]:
    """Add the live stamps the log is missing; never drop a recent one."""
    now = now or dt.datetime.now(dt.timezone.utc)
    cut = now - dt.timedelta(hours=window_h)
    kept, have = [], set()
    for ts in existing:
        try:
            when = _parse(ts)
        except (ValueError, TypeError):
            continue
        if when > cut:
            kept.append(ts)
            have.add(when.replace(microsecond=0))
    added = []
    for ts in live:
        try:
            when = _parse(ts).replace(microsecond=0)
        except (ValueError, TypeError):
            continue
        if when > cut and when not in have:
            kept.append(ts)
            have.add(when)
            added.append(ts)
    return sorted(kept), added


def check_identity(yt, expected_id: str) -> str:
    """The token must belong to the channel the key names, or refuse."""
    mine = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    if mine != expected_id:
        raise SystemExit(f"refusing: token is {mine}, key names {expected_id}")
    return mine


def live_stamps(yt, channel_id: str, limit: int = 50) -> list[str]:
    ch = yt.channels().list(part="contentDetails", id=channel_id).execute()["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    out, token = [], None
    while len(out) < limit:
        r = yt.playlistItems().list(part="contentDetails", playlistId=uploads,
                                    maxResults=50, pageToken=token).execute()
        for item in r["items"]:
            out.append(item["contentDetails"].get("videoPublishedAt"))
        token = r.get("nextPageToken")
        if not token:
            break
    return [t for t in out if t]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default=None, help="one channel (default: all with a token)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--window-hours", type=int, default=WINDOW_H)
    args = ap.parse_args()

    import yt_auth
    from googleapiclient.discovery import build

    log = PS._load_upload_log()
    slugs = [args.slug] if args.slug else [s for s in PS.CHANNELS
                                           if os.path.exists(os.path.expanduser(
                                               f"~/.config/content-lab/yt_token_{s}.json"))]
    total_added = 0
    for slug in slugs:
        cfg = PS.CHANNELS[slug]
        channel_id = cfg["channel_id"]
        yt_auth.TOKEN_PATH = os.path.expanduser(f"~/.config/content-lab/yt_token_{slug}.json")
        try:
            creds = yt_auth.load_credentials(channel_id)
            yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
            check_identity(yt, channel_id)
            live = live_stamps(yt, channel_id)
        except SystemExit as exc:
            print(f"{slug}: {exc}", file=sys.stderr)
            continue
        except Exception as exc:  # noqa: BLE001 - a dead credential is not a zero
            print(f"{slug}: BLIND -- {type(exc).__name__}: {str(exc)[:90]}", file=sys.stderr)
            continue

        keys = PS._ledger_keys(channel_id)
        union = set()
        for key in keys:
            union.update(log["channels"].get(key, []))
        before = len(union)
        # Write the union under the canonical key only: the same stamp under two
        # keys is one upload, and the cap now counts the union.
        kept, added = merge_stamps(sorted(union), live, args.window_hours)
        log["channels"][channel_id] = kept
        if added:
            print(f"{slug}: +{len(added)} live uploads -> {sorted(added)[-3:]}")
            total_added += len(added)
        cap24 = len([t for t in kept
                     if _parse(t) > dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)])
        print(f"{slug}: {before} -> {len(kept)} stamps in {args.window_hours}h, "
              f"cap counts {cap24}/24h")

    if args.apply and total_added:
        PS._write_upload_log(log)
        print(f"wrote {os.path.relpath(UPLOAD_LOG, ROOT)} (+{total_added})")
    elif total_added:
        print("dry run -- pass --apply to write")
    return 0


if __name__ == "__main__":
    sys.exit(main())
