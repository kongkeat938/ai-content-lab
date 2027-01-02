"""Every clip gets analysed, not just the newest one.

K, 2026-12-09: "ควรจะวิเคราะห์แต่ละคลิปที่ทำลงไปด้วย". The retention curve showed
60-75% of viewers leave inside the first 60 seconds while those who stay watch to
the end, so per-clip numbers -- not channel averages -- say which clip opened
badly. This prints one row per video and writes docs/RETENTION.md.

    python3 scripts/analyze_retention.py            # both channels
    python3 scripts/analyze_retention.py --json out.json
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import urllib.parse
import urllib.request

import yt_duration

# K, 2027-01-02: two channels only -- the retired ones must not appear in RETENTION.md either.
_ALL_CHANNELS = (("dharma", "YT_CH2_REFRESH_TOKEN"), ("genx", "YT_CH1_REFRESH_TOKEN"),
                 ("kongkeat", "YT_CH4_REFRESH_TOKEN"))
try:
    import channel_scope
    CHANNELS = tuple(c for c in _ALL_CHANNELS if c[0] in channel_scope.active())
except Exception:      # an unreadable scope must not silently shrink the report to nothing
    CHANNELS = _ALL_CHANNELS
TOKEN_URL = "https://oauth2.googleapis.com/token"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
DATA = "https://www.googleapis.com/youtube/v3/videos"
TARGET_2MIN = os.environ.get("TARGET_2MIN", "40")   # percent; docs/DECISION-2026-11-09.md


def token(refresh: str) -> str:
    body = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ[refresh],
        "grant_type": "refresh_token",
    }).encode()
    with urllib.request.urlopen(TOKEN_URL, data=body, timeout=30) as r:
        return json.load(r)["access_token"]


def get(url: str, tok: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def curve(tok: str, vid: str, start: str, end: str) -> list:
    q = {"ids": "channel==MINE", "startDate": start, "endDate": end,
         "metrics": "audienceWatchRatio", "dimensions": "elapsedVideoTimeRatio",
         "filters": f"video=={vid}"}
    return get(f"{ANALYTICS}?{urllib.parse.urlencode(q)}", tok).get("rows", [])


def at(rows: list, ratio: float) -> float:
    """Viewers still watching at this fraction of the video, percent."""
    if not rows:
        return 0.0
    best = min(rows, key=lambda r: abs(float(r[0]) - ratio))
    return round(float(best[1]) * 100, 1)


def analyse(channel: str, tok: str, start: str, end: str) -> list:
    q = {"ids": "channel==MINE", "startDate": start, "endDate": end,
         "metrics": "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage",
         "dimensions": "video", "sort": "-estimatedMinutesWatched", "maxResults": "50"}
    rows = get(f"{ANALYTICS}?{urllib.parse.urlencode(q)}", tok).get("rows", [])
    ids = [r[0] for r in rows]
    meta = {}
    for i in range(0, len(ids), 50):
        v = get(f"{DATA}?part=contentDetails,snippet&id={','.join(ids[i:i + 50])}", tok)
        for it in v["items"]:
            meta[it["id"]] = (yt_duration.seconds(it["contentDetails"]["duration"]),
                              it["snippet"]["title"][:60])
    out = []
    for vid, views, mins, avd, avp in rows:
        dur, title = meta.get(vid, (0, ""))
        c = curve(tok, vid, start, end)
        out.append({
            "channel": channel, "video": vid, "title": title, "seconds": dur,
            "views": views, "watch_minutes": mins,
            "avg_seconds": round(avd), "avg_percent": round(avp, 2),
            "keep_60s": at(c, 60 / dur) if dur else 0.0,
            "keep_2min": at(c, 120 / dur) if dur else 0.0,
            "keep_half": at(c, 0.5), "keep_end": at(c, 0.99),
        })
    return out


def verdict(row: dict) -> str:
    if row["seconds"] < 120:
        return "short"
    if row["keep_2min"] >= float(TARGET_2MIN):
        return "ok"
    if row["keep_2min"] >= 25:
        return "weak"
    return "bad"


def main() -> int:
    ap = argparse.ArgumentParser()
    # The window was pinned to 2026-10-01..2026-12-09 and would have measured October for ever
    # (2026-12-24: the ch4 clips published today were invisible to it). The last 28 days is the
    # window the other analytics tools use.
    today = datetime.date.today()
    ap.add_argument("--start", default=(today - datetime.timedelta(days=28)).isoformat())
    ap.add_argument("--end", default=today.isoformat())
    ap.add_argument("--json", default="")
    ap.add_argument("--markdown", default="docs/RETENTION.md")
    a = ap.parse_args()

    rows = []
    for name, env in CHANNELS:
        if not os.environ.get(env):
            print(f"skip {name}: {env} not set", file=sys.stderr)
            continue
        rows += analyse(name, token(env), a.start, a.end)

    longform = [r for r in rows if r["seconds"] >= 120]
    longform.sort(key=lambda r: -r["watch_minutes"])
    print(f"{'video':13} {'ch':7} {'len':>6} {'views':>6} {'keep60':>7} {'keep2m':>7} {'half':>6} {'end':>6}  verdict")
    for r in longform:
        print(f"{r['video']:13} {r['channel']:7} {r['seconds']//60:3d}m{r['seconds']%60:02d} "
              f"{r['views']:6d} {r['keep_60s']:6.1f}% {r['keep_2min']:6.1f}% "
              f"{r['keep_half']:5.1f}% {r['keep_end']:5.1f}%  {verdict(r)}  {r['title'][:40]}")

    if a.markdown:
        os.makedirs(os.path.dirname(a.markdown) or ".", exist_ok=True)
        lines = [
            "# Retention by clip (generated -- do not edit)",
            "",
            f"Window {a.start} .. {a.end}. Target: keep_2min >= {TARGET_2MIN}%.",
            "keep60 = viewers still watching at 60 s, keep2m at 120 s, half/end at 50%/99% of the file.",
            "",
            "| video | channel | length | views | keep60 | keep2m | half | end | verdict |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for r in longform:
            lines.append(f"| {r['video']} | {r['channel']} | {r['seconds']//60}m | {r['views']} | "
                         f"{r['keep_60s']}% | {r['keep_2min']}% | {r['keep_half']}% | "
                         f"{r['keep_end']}% | {verdict(r)} |")
        with open(a.markdown, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"\nwrote {a.markdown}")

    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
        print(f"wrote {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
