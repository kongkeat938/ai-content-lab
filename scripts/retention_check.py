#!/usr/bin/env python3
"""Measure where long-form viewers leave, from YouTube's own retention curve.

Watch-hours are the YPP gate, and they are set by two numbers: how many people
arrive, and how long they stay. The rails measured neither. Measured 2026-12-15 on
the night compilations:

    lZ3HJ9aZwJs (94 min, 100 views): 100 at 1%, 0.25 at 2%, 0.17 at 3%, 0.056 at 25%
    3ktmh37ofsE (94 min,  87 views): 100 at 1%, 0.23 at 2%, 0.13 at 3%, 0.032 at 25%

`audienceWatchRatio` is the watch time at one point **divided by the video's own average**,
not the share of viewers still there (measured 2026-12-29: a video reported 1.07 at 30 s, which
no share-of-viewers can be). So the ratio column says *where* the drop is, and the absolute
number that sets watch-hours is the average view duration, which this report now prints beside it.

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


CALLS = {"data": 0, "analytics": 0}


def get(token: str, url: str, params: dict) -> dict:
    CALLS["analytics" if "youtubeanalytics" in url else "data"] += 1
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"Authorization": f"Bearer {token}"})
    return json.load(urllib.request.urlopen(req))


from yt_duration import seconds  # noqa: E402  (one duration parser in the repo)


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


def watch_time(token: str, video: str, days: int) -> tuple[float, int]:
    """Minutes actually watched and views for one video -- absolute, so it can be summed."""
    end = dt.date.today()
    r = get(token, "https://youtubeanalytics.googleapis.com/v2/reports",
            {"ids": "channel==MINE", "startDate": str(end - dt.timedelta(days=days)),
             "endDate": str(end), "metrics": "estimatedMinutesWatched,views",
             "filters": f"video=={video}"})
    rows = r.get("rows") or []
    if not rows:
        return 0.0, 0
    return float(rows[0][0]), int(rows[0][1])


def at(points: list[tuple[float, float]], ratio: float) -> float | None:
    if not points:
        return None
    return min(points, key=lambda p: abs(p[0] - ratio))[1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--slug", action="append", default=None,
                    help="channel slug; repeatable")
    ap.add_argument("--days", type=int, default=45)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quota-log", default=None,
                    help="append one JSON line of API usage to this file")
    a = ap.parse_args()
    slugs = a.slug or list(TOKENS)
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
            mins = seconds(v["contentDetails"]["duration"]) / 60
            watched, wviews = watch_time(token, v["id"], a.days)
            # No views in the window means NO DATA, not a 0.00-minute average: a zero here would
            # be picked as the worst clip and reported as a cliff that does not exist.
            avg = watched / wviews if wviews else None
            rows.append({"id": v["id"], "title": v["snippet"]["title"][:60],
                         "minutes": int(mins),
                         "lifetime_views": int(v["statistics"].get("viewCount", 0)),
                         "window_views": wviews,
                         "keep_2pct": round(at(c, 0.02) or 0, 3),
                         "keep_10pct": round(at(c, 0.10) or 0, 3),
                         "keep_25pct": round(at(c, 0.25) or 0, 3),
                         "avg_min": round(avg, 2) if avg is not None else None,
                         "share": round(avg / mins, 4) if (avg is not None and mins) else None})
        report[slug] = rows
    usage = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
             "slugs": slugs, "days": a.days,
             "data_api_calls": CALLS["data"], "data_units_est": CALLS["data"],
             "analytics_calls": CALLS["analytics"],
             "note": "units are an ESTIMATE: channels/playlistItems/videos cost 1 each per the "
                     "Data API table; Analytics has its own quota and is not counted here"}
    if a.quota_log:
        os.makedirs(os.path.dirname(a.quota_log) or ".", exist_ok=True)
        with open(a.quota_log, "a", encoding="utf-8") as f:
            f.write(json.dumps(usage, ensure_ascii=False) + "\n")
    if a.json:
        report["_usage"] = usage
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 0
    print(f"api: data_calls={CALLS['data']} (units est {CALLS['data']}) "
          f"analytics_calls={CALLS['analytics']}")
    for slug, rows in report.items():
        print(f"== {slug}: {len(rows)} long-form(s) with a retention curve")
        for r in sorted(rows, key=lambda x: -x["lifetime_views"]):
            avd = (f"{r['avg_min']:5.2f}m ({r['share']:.1%} of the file)"
                   if r["avg_min"] is not None else "no data in window")
            print(f"  {r['id']} {r['minutes']:3d}m lifetime_views={r['lifetime_views']:5d}  "
                  f"{a.days}d_AVD={avd}  "
                  f"ratio 2%={r['keep_2pct']:.2f} 10%={r['keep_10pct']:.2f} "
                  f"25%={r['keep_25pct']:.2f}  {r['title']}")
        measured = [r for r in rows if r["share"] is not None]
        if measured:
            worst = min(measured, key=lambda r: r["share"])
            print(f"  the cliff, in absolute minutes: {worst['id']} keeps "
                  f"{worst['avg_min']:.2f} min of a {worst['minutes']}-min file "
                  f"({worst['share']:.1%}) over {a.days} days -- average view duration, "
                  f"not the view count, is what the next build has to move")
        elif rows:
            print(f"  no long-form on {slug} has watch time in the last {a.days} days: "
                  f"BLIND, not zero -- nothing here says the clips are bad, only that "
                  f"nobody watched them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
