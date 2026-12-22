#!/usr/bin/env python3
"""Every id a manifest calls published must still answer for itself -- no credential needed.

The other live guard (`verify_live_manifest.py`) needs a refresh token per channel, so it
is blind wherever those tokens are absent, and on 2026-12-22 the case factory recorded the
mutation "stale video id in a manifest" as SURVIVED: a row can carry an 11-character id
that died (deleted, private, never uploaded) and every offline guard still passes.

YouTube's oEmbed endpoint answers public videos with 200 and a missing id with 404, so one
unauthenticated request witnesses it. 401/403 means the video exists but is unlisted or
private -- unwitnessable without a token, which is BLIND, never a pass.

    python3 scripts/verify_video_ids.py [manifest ...]

Exit 0 = every id witnessed live, 1 = at least one id is dead, 2 = blind.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = ["content/ch1_publish.json", "content/ch2_publish.json", "content/ch4_publish.json"]
TIMEOUT = 15


def rows(doc) -> list[dict]:
    if isinstance(doc, list):
        return doc
    out = []
    for field in ("videos", "shorts"):
        v = doc.get(field)
        if isinstance(v, list):
            out.extend(v)
        elif isinstance(v, dict):
            out.extend(v.values())
    return out


def manifest_ids(path: str) -> list[str]:
    doc = json.load(open(os.path.join(ROOT, path), encoding="utf-8"))
    return [str(r["video_id"]) for r in rows(doc)
            if isinstance(r, dict) and r.get("video_id")]


def witness(video_id: str) -> str:
    """live | dead | blind"""
    url = f"https://www.youtube.com/oembed?url=https://youtu.be/{video_id}&format=json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=TIMEOUT) as r:
            return "live" if r.status == 200 else "blind"
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            return "dead"
        return "blind"
    except Exception:
        return "blind"


def main(argv: list[str]) -> int:
    paths = argv[1:] or DEFAULT
    dead, blind, live = [], [], 0
    for path in paths:
        if not os.path.exists(os.path.join(ROOT, path)):
            continue
        for vid in sorted(set(manifest_ids(path))):
            state = witness(vid)
            if state == "dead":
                dead.append(f"{path}: {vid} is not on YouTube")
                print(f"DEAD  {path}: {vid}")
            elif state == "blind":
                blind.append(f"{path}: {vid} could not be witnessed")
                print(f"BLIND {path}: {vid}")
            else:
                live += 1
    print(f"\n{live} live, {len(dead)} dead, {len(blind)} blind")
    if dead:
        return 1
    if blind:
        print("BLIND: an id that cannot be witnessed is not a pass")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
