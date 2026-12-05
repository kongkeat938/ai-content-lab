#!/usr/bin/env python3
"""One live video must not appear twice in a manifest, and every id must look like one.

Measured 2026-12-03: the case factory duplicated an entry in content/ch2_publish.json
and no guard noticed. A duplicated entry means the publisher sees two queue items for
one video -- one of them can never be published, and the daily cap counts both.

Measured 2026-12-05: the same mutation survived again once the newest entry was a
"ready" row with no video_id yet -- the id checks below only see rows that already
carry one. So a queue item is now compared by its source file too: two not-yet-
published rows may not point at the same video.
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


def source(row: dict) -> str:
    """The file a queue item will upload (a release URL or a local path)."""
    return (row.get("video_url") or row.get("file") or "").strip()


def main() -> int:
    bad, seen = [], {}
    for path in FILES:
        if not os.path.exists(os.path.join(ROOT, path)):
            continue
        all_rows = [r for r in rows(path) if isinstance(r, dict)]
        keys = [r.get("key") for r in all_rows if r.get("key")]
        for k in sorted({k for k in keys if keys.count(k) > 1}):
            bad.append(f"{path}: key {k!r} appears {keys.count(k)} times")
        queued = {}
        for r in all_rows:
            if r.get("video_id"):
                continue
            src = source(r)
            if not src:
                continue
            if src in queued:
                bad.append(f"{path}: {r.get('key')} and {queued[src]} upload the same file "
                           f"({src.rsplit('/', 1)[-1]}) -- one of them can never publish")
            else:
                queued[src] = r.get("key")
        ids = []
        for r in all_rows:
            if not r.get("video_id"):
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
