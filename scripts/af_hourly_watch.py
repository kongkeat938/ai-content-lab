#!/usr/bin/env python3
"""Read PCSEV's view counts every hour and append one line per video.

The RSS feed lags and the Analytics API needs a key this repo does not have, so the number comes
from the public watch page (`"viewCount":"N"`), which is the same figure a viewer sees. One line per
video per run, so a flat line is visible within hours instead of at the end of the week.

    python3 scripts/af_hourly_watch.py            # append to content/af_shorts/hourly.jsonl

Exits 1 when the channel cannot be read at all: a silent zero would look like "no views".
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

CHANNEL = "UC7gCIu4G_7QCEJ8hJ-34zoQ"
OUT = os.path.join("content", "af_shorts", "hourly.jsonl")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def fetch(url: str, attempts: int = 3) -> str:
    """YouTube answers 429 when a runner IP is hot. Back off with jitter instead of dying on the
    first refusal: a rate limit is not a broken rail, and the previous code turned it into one."""
    last: Exception | None = None
    for i in range(attempts):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "th,en"})
        try:
            return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code != 429 and exc.code < 500:
                raise
            time.sleep(5 * (i + 1) + random.uniform(0, 3))
    raise last  # type: ignore[misc]


def channel_videos() -> list[str]:
    try:
        xml = fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL}")
    except urllib.error.HTTPError as exc:
        print(f"  channel feed: http {exc.code}", file=sys.stderr)
        return []
    return [e.findtext("yt:videoId", namespaces=NS)
            for e in ET.fromstring(xml).findall("a:entry", NS)]


def views(vid: str) -> int | None:
    try:
        page = fetch(f"https://www.youtube.com/watch?v={vid}")
    except urllib.error.HTTPError as exc:
        print(f"  {vid}: http {exc.code}", file=sys.stderr)
        return None
    m = re.search(r'"viewCount":"(\d+)"', page)
    return int(m.group(1)) if m else None


def main() -> int:
    ids = channel_videos()
    if not ids:
        print("RAIL UNREADABLE: the channel feed returned no entries", file=sys.stderr)
        return 1
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows, ok = [], 0
    for vid in ids:
        v = views(vid)
        if v is None:
            continue
        ok += 1
        rows.append({"at": now, "video_id": vid, "views": v})
    if not ok:
        print("RAIL UNREADABLE: not one watch page could be read", file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    total = sum(r["views"] for r in rows)
    print(f"{now}  {ok}/{len(ids)} videos read, channel total {total} views")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
