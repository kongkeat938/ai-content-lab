#!/usr/bin/env python3
"""One live video must not appear twice in a manifest, and every id must look like one.

Measured 2026-12-03: the case factory duplicated an entry in content/ch2_publish.json
and no guard noticed. A duplicated entry means the publisher sees two queue items for
one video -- one of them can never be published, and the daily cap counts both.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("content/ch1_publish.json", "content/ch2_publish.json",
         "content/ch1_shorts.json", "content/ch2_shorts.json")
ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def rows(path):
    data = json.load(open(os.path.join(ROOT, path), encoding="utf-8"))
    v = data.get("videos") or data.get("shorts") or []
    return list(v.values()) if isinstance(v, dict) else v


def main() -> int:
    bad, seen = [], {}
    for path in FILES:
        if not os.path.exists(os.path.join(ROOT, path)):
            continue
        ids = []
        for r in rows(path):
            if not isinstance(r, dict) or not r.get("video_id"):
                continue
            vid = r["video_id"]
            if not ID.match(vid):
                bad.append(f"{path}: {vid!r} is not a YouTube id")
            ids.append(vid)
            if vid in seen and seen[vid] != path:
                bad.append(f"{vid} is in both {seen[vid]} and {path}")
        dupes = {i for i in ids if ids.count(i) > 1}
        for d in sorted(dupes):
            bad.append(f"{path}: {d} appears {ids.count(d)} times")
        for vid in ids:
            seen.setdefault(vid, path)
    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print("OK: no video appears twice in a manifest and every id is well formed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
