#!/usr/bin/env python3
"""Measure where long-form viewers leave, from YouTube's own retention curve.

Watch-hours are the YPP gate, and they are set by two numbers: how many people
arrive, and how long they stay. The rails measured neither. Measured 2026-12-15 on
the night compilations:

    lZ3HJ9aZwJs (94 min, 100 views): 100% at 1%, 25% at 2%, 17% at 3%, 5.6% at 25%
    3ktmh37ofsE (94 min,  87 views): 100% at 1%, 23% at 2%, 13% at 3%, 3.2% at 25%

Three quarters of the audience is gone inside the first two minutes, and the 4-6% who
stay are worth ~3.4 h of watch time between them. That is the number to move, and it
cannot be seen from a view count.

    python3 scripts/retention_check.py                  # every channel with a token
    python3 scripts/retention_check.py --slug dharma --days 30 --json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

TOKENS = {"genx": "YT_CH1_REFRESH_TOKEN", "dharma": "YT_CH2_REFRESH_TOKEN",
          "ch3": "YT_CH3_REFRESH_TOKEN", "ch4": "YT_CH4_REFRESH_TOKEN"}
LONG_MIN_SECONDS = 1200


def access_token(refresh: str) -> str:
    body = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": refresh, "grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen(
        "https://oauth2.googleapis.com/token", body))["access_token"]


def get(token: str, url: str, params: dict) -> dict:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"Authorization": f"Bearer {token}"})
    return json.load(urllib.request.urlopen(req))


def seconds(iso: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 3600 + mi * 60 + s


def long_forms(token: str, limit: int = 50) -> list[dict]:
    ch = get(token, "https://www.googleapis.com/youtube/v3/channels",
             {"part": "contentDetails", "mine": "true"})["items"][0]
    up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = get(token, "https://www.googleapis.com/youtube/v3/playlistItems",
                {"part": "contentDetails", "playlistId": up,
                 "maxResults": str(limit)})["items"]
    ids = [i["contentDetails"]["videoId"] for i in items]
    out: list[dict] = []
    for i in range(0, len(ids), 50):
        r = get(token, "https://www.googleapis.com/youtube/v3/videos",
                {"part": "contentDetails,statistics,snippet", "id": ",".join(ids[i:i + 50])})
        out += r.get("items", [])
    return [v for v in out if seconds(v["contentDetails"]["duration"]) >= LONG_MIN_SECONDS]


def curve(token: str, video: str, days: int) -> list[tuple[float, float]]:
    end = dt.date.today()
    r = get(token, "https://youtubeanalytics.googleapis.com/v2/reports",
            {"ids": "channel==MINE", "startDate": str(end - dt.timedelta(days=days)),
             "endDate": str(end), "metrics": "audienceWatchRatio",
             "dimensions": "elapsedVideoTimeRatio", "filters": f"video=={video}"})
    return [(row[0], row[1]) for row in r.get("rows", [])]


def at(points: list[tuple[float, float]], ratio: float) -> float | None:
    if not points:
        return None
    return min(points, key=lambda p: abs(p[0] - ratio))[1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--slug", default=None)
    ap.add_argument("--days", type=int, default=45)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    slugs = [a.slug] if a.slug else list(TOKENS)
    report: dict[str, list] = {}
    for slug in slugs:
        refresh = os.environ.get(TOKENS[slug])
        if not refresh:
            continue
        token = access_token(refresh)
        rows = []
        for v in long_forms(token):
            c = curve(token, v["id"], a.days)
            if not c:
                continue
            rows.append({"id": v["id"], "title": v["snippet"]["title"][:60],
                         "minutes": seconds(v["contentDetails"]["duration"]) // 60,
                         "views": int(v["statistics"].get("viewCount", 0)),
                         "keep_2pct": round(at(c, 0.02) or 0, 3),
                         "keep_10pct": round(at(c, 0.10) or 0, 3),
                         "keep_25pct": round(at(c, 0.25) or 0, 3)})
        report[slug] = rows
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 0
    for slug, rows in report.items():
        print(f"== {slug}: {len(rows)} long-form(s) with a retention curve")
        for r in sorted(rows, key=lambda x: -x["views"]):
            print(f"  {r['id']} {r['minutes']:3d}m {r['views']:5d} views  "
                  f"kept 2%={r['keep_2pct']:.2f} 10%={r['keep_10pct']:.2f} "
                  f"25%={r['keep_25pct']:.2f}  {r['title']}")
        if rows:
            worst = min(rows, key=lambda r: r["keep_2pct"])
            print(f"  the 2-minute cliff: {1 - worst['keep_2pct']:.0%} of viewers leave "
                  f"before 2% of the file on {worst['id']} -- this, not the view count, "
                  f"is what the next build has to move")
    return 0


if __name__ == "__main__":
    sys.exit(main())
