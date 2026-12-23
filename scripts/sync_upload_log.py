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
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import publish_shorts as PS  # noqa: E402
import yt_duration  # noqa: E402 -- one ISO-8601 parser

UPLOAD_LOG = PS.UPLOAD_LOG
WINDOW_H = 48
# One post is one stamp, but two clocks write it: a rail's `note_upload()` records
# the moment its upload call returned, and YouTube's `publishedAt` lands about a
# minute later (measured 2026-12-14: 07:23:49 and 07:24:51 for one dharma Short).
# Exact-timestamp dedupe missed that, so the cap counted 5 posts where dharma had
# made 4. The rail's own spacing is 2 h, so a 10-minute cluster cannot hide a real
# second post.
DEDUPE_MINUTES = 10


def _parse(ts) -> dt.datetime:
    return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def _collapse(stamps: list[str], minutes: int = DEDUPE_MINUTES) -> list[str]:
    """Keep one stamp per upload: the first of any cluster within `minutes`."""
    out: list[dt.datetime] = []
    raw: list[str] = []
    for ts in sorted(stamps, key=lambda s: _parse(s)):
        try:
            when = _parse(ts)
        except (ValueError, TypeError):
            continue
        if out and (when - out[-1]) < dt.timedelta(minutes=minutes):
            continue
        out.append(when)
        raw.append(ts)
    return raw


def merge_stamps(existing: list[str], live: list[str], window_h: int = WINDOW_H,
                 now: dt.datetime | None = None) -> tuple[list[str], list[str]]:
    """Add the live stamps the log is missing; never drop a recent one."""
    now = now or dt.datetime.now(dt.timezone.utc)
    cut = now - dt.timedelta(hours=window_h)
    kept, have = [], []
    for ts in existing:
        try:
            when = _parse(ts)
        except (ValueError, TypeError):
            continue
        if when > cut:
            kept.append(ts)
            have.append(when.replace(microsecond=0))
    kept = _collapse(kept)
    added = []
    for ts in live:
        try:
            when = _parse(ts).replace(microsecond=0)
        except (ValueError, TypeError):
            continue
        if when <= cut:
            continue
        if any(abs(when - h) < dt.timedelta(minutes=DEDUPE_MINUTES) for h in have):
            continue
        kept.append(ts)
        have.append(when)
        added.append(ts)
    return sorted(_collapse(kept)), added


def check_identity(yt, expected_id: str) -> str:
    """The token must belong to the channel the key names, or refuse."""
    mine = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    if mine != expected_id:
        raise SystemExit(f"refusing: token is {mine}, key names {expected_id}")
    return mine


def _seconds(iso: str) -> int:
    return yt_duration.seconds(iso)


SHORT_MAX_SECONDS = 180  # YouTube's own limit for a Short; ours is 60


def live_items(yt, channel_id: str, limit: int = 200) -> list[dict]:
    """The channel's uploads, newest first: id, title, publishedAt.

    The title matters as much as the id: a Short the manifest never recorded can
    still be recognised by the line it speaks, which is what stops a rail from
    posting the same story twice.
    """
    ch = yt.channels().list(part="contentDetails", id=channel_id).execute()["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    found, token = [], None
    while len(found) < limit:
        r = yt.playlistItems().list(part="snippet,contentDetails", playlistId=uploads,
                                    maxResults=50, pageToken=token).execute()
        for item in r["items"]:
            found.append({"video_id": item["contentDetails"].get("videoId"),
                          "title": item["snippet"].get("title", ""),
                          "published_at": item["contentDetails"].get("videoPublishedAt")})
        token = r.get("nextPageToken")
        if not token:
            break
    found = [f for f in found if f["video_id"] and f["published_at"]][:limit]
    # Duration decides whether an upload may enter a Shorts manifest at all, so it is
    # fetched here rather than guessed later.
    ids = [f["video_id"] for f in found]
    for i in range(0, len(ids), 50):
        r = yt.videos().list(part="contentDetails", id=",".join(ids[i:i + 50])).execute()
        for v in r.get("items", []):
            secs = _seconds(v["contentDetails"]["duration"])
            for f in found:
                if f["video_id"] == v["id"]:
                    f["seconds"] = secs
    return found


def live_stamps(yt, channel_id: str, limit: int = 200) -> list[str]:
    return [item["published_at"] for item in live_items(yt, channel_id, limit)]


def reconcile_manifest(manifest: dict, live: list[dict]) -> list[str]:
    """Add the live uploads the manifest never recorded, under a `live-` key.

    Measured 2026-12-01: `content/ch2_shorts.json` ended at 2026-11-26 while the
    channel had four newer uploads, three of them from another rail, and the four
    motion stories uploaded by hand were never in it at all -- so a rail that
    dedupes on the manifest would have posted them again.
    """
    shorts = manifest.setdefault("shorts", {})
    known = {v.get("video_id") for v in shorts.values() if isinstance(v, dict)}
    added, skipped = [], []
    for item in live:
        if item["video_id"] in known:
            continue
        # A live upload is not a Short just because it is newer than the manifest.
        # Measured 2026-12-03: this loop had pulled 25 long-forms (up to 2h04m) into
        # the Shorts manifests, where they counted against the daily cap and were
        # deduped as if they were Shorts. The caller passes `seconds`; unknown = keep
        # out, because a wrong entry costs a slot and a missing one costs nothing.
        secs = item.get("seconds")
        if secs is None or secs > SHORT_MAX_SECONDS:
            skipped.append({"video_id": item["video_id"], "seconds": secs})
            continue
        shorts[f"live-{item['video_id']}"] = {
            "video_id": item["video_id"],
            "url": f"https://youtu.be/{item['video_id']}",
            "title": item["title"],
            "posted_at": item["published_at"],
            "source": "live-reconcile",
        }
        known.add(item["video_id"])
        added.append(item["video_id"])
    for s_ in skipped:
        print(f"  not a Short, left out of the manifest: {s_['video_id']} ({s_['seconds']}s)")
    return added


def dedupe(manifest: dict) -> list[str]:
    """Drop a second entry for a video already recorded under an earlier key.

    A union merge of two writers can leave both `293` and `live-<id>` for the same
    upload (measured 2026-12-18 on ch2_shorts.json, which turned test_manifest_ids
    red). Numbered keys win because the pool indexes by them.
    """
    shorts = manifest.get("shorts") or {}
    seen: set[str] = set()
    dropped: list[str] = []
    for key in sorted(shorts, key=lambda k: (str(k).startswith("live-"), str(k))):
        entry = shorts[key] if isinstance(shorts[key], dict) else {}
        vid = entry.get("video_id")
        if not vid:
            continue
        if vid in seen:
            dropped.append(key)
        else:
            seen.add(vid)
    for key in dropped:
        shorts.pop(key, None)
    return dropped


def merge_into_manifest(path: str, live: list[dict]) -> list[str]:
    """Re-read the manifest at write time and add only what is still missing.

    Measured 2026-12-14: this reconcile read `content/ch2_shorts.json` at 20:00:12
    and the publisher recorded Short 153 (video vmxDVOwWDyk) at 20:00:20, so the
    write put the same video in twice -- key 153 and live-vmxDVOwWDyk -- and
    test_manifest_ids went red. Reading again right before the write turns the
    whole-file overwrite into a merge into whatever the other writer left.
    """
    with open(path, encoding="utf-8") as fh:
        manifest = json.load(fh)
    added = reconcile_manifest(manifest, live)
    dropped = dedupe(manifest)
    for key in dropped:
        print(f"  dropped the second entry for the same upload: {key}")
    if added or dropped:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
    return added


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default=None, help="one channel (default: all with a token)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--window-hours", type=int, default=WINDOW_H)
    ap.add_argument("--no-manifest", action="store_true",
                    help="only touch the upload log, not the channel manifest")
    ap.add_argument("--dedupe-only", action="store_true",
                    help="drop a second entry for the same upload in each manifest, "
                         "no API call (run it after a union merge)")
    args = ap.parse_args()

    if args.dedupe_only:
        # A union merge can leave `293` and `live-<id>` for one upload. Nothing
        # re-ran the dedupe afterwards, so the pair sat in main for hours and the
        # nightly guard was the only reader (measured 2026-12-23 on ch2_shorts).
        fixed = 0
        for slug, cfg in PS.CHANNELS.items():
            path = cfg["manifest"]
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as fh:
                manifest = json.load(fh)
            dropped = dedupe(manifest)
            if dropped:
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(manifest, fh, ensure_ascii=False, indent=1)
                    fh.write("\n")
                print(f"{slug}: dropped {len(dropped)} duplicate entr(y/ies): {dropped}")
                fixed += len(dropped)
        print(f"dedupe done ({fixed} dropped)")
        return 0

    import yt_auth
    from googleapiclient.discovery import build

    log = PS._load_upload_log()
    slugs = [args.slug] if args.slug else [s for s in PS.CHANNELS
                                           if os.path.exists(os.path.expanduser(
                                               f"~/.config/content-lab/yt_token_{s}.json"))]
    total_added = 0
    pending: list[tuple[str, list]] = []
    for slug in slugs:
        cfg = PS.CHANNELS[slug]
        channel_id = cfg["channel_id"]
        yt_auth.TOKEN_PATH = os.path.expanduser(f"~/.config/content-lab/yt_token_{slug}.json")
        try:
            creds = yt_auth.load_credentials(channel_id)
            yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
            check_identity(yt, channel_id)
            live = live_items(yt, channel_id)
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
        kept, added = merge_stamps(sorted(union), [i["published_at"] for i in live],
                                   args.window_hours)
        log["channels"][channel_id] = kept
        if added:
            print(f"{slug}: +{len(added)} live uploads -> {sorted(added)[-3:]}")
            total_added += len(added)
        cap24 = len([t for t in kept
                     if _parse(t) > dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)])
        print(f"{slug}: {before} -> {len(kept)} stamps in {args.window_hours}h, "
              f"cap counts {cap24}/24h")
        if not args.no_manifest:
            with open(cfg["manifest"], encoding="utf-8") as fh:
                fresh = json.load(fh)
            new_ids = reconcile_manifest(fresh, live)
            if new_ids:
                pending.append((cfg["manifest"], live))
                print(f"{slug}: manifest +{len(new_ids)} live uploads it never recorded")

    if args.apply:
        if total_added:
            PS._write_upload_log(log)
            print(f"wrote {os.path.relpath(UPLOAD_LOG, ROOT)} (+{total_added})")
        for path, live in pending:
            added = merge_into_manifest(path, live)
            print(f"wrote {os.path.relpath(path, ROOT)} (+{len(added)} still missing)")
    elif total_added or pending:
        print("dry run -- pass --apply to write")
    return 0


if __name__ == "__main__":
    sys.exit(main())
