#!/usr/bin/env python3
"""Where the viewers actually leave -- the retention curve, measured.

AVD says *how long* the average viewer stays; it cannot say *where* they go. The Analytics
API can: `audienceWatchRatio` against `elapsedVideoTimeRatio` is the curve Studio draws under
the video. This script reads that curve for the channel's own long-forms and reports the level
at the points that matter plus the biggest single cliff between neighbouring buckets.

Decisions belong to the cliff: a drop at the very start is a promise problem, a drop at a fixed
minute is structure (a chapter that sounds like an ending, a mid-roll CTA, a loud music change),
and a flat-then-gone tail is a length problem, not a quality one.

    python3 scripts/retention_curve.py --channel dharma
    python3 scripts/retention_curve.py --channel dharma --min-duration 3600 --top 6
    python3 scripts/retention_curve.py --channel dharma --video <id>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analytics as A  # noqa: E402  -- one reader of the Analytics API, reused


def curve_for(token: str, video: str, start: str, end: str) -> list[tuple[float, float]]:
    """(position in the video as a share of its duration, share of viewers still watching)."""
    params = {"ids": "channel==MINE", "startDate": start, "endDate": end,
              "metrics": "audienceWatchRatio", "dimensions": "elapsedVideoTimeRatio",
              "filters": f"video=={video}", "maxResults": "200"}
    req = urllib.request.Request(
        "https://youtubeanalytics.googleapis.com/v2/reports?" + urllib.parse.urlencode(params),
        headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=60) as fh:
        rows = json.load(fh).get("rows", [])
    return [(float(r[0]), float(r[1])) for r in rows if len(r) >= 2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True, choices=sorted(A.CHANNELS))
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--min-duration", type=int, default=1200, help="seconds; long-forms only")
    ap.add_argument("--top", type=int, default=5, help="how many videos, by watch time")
    ap.add_argument("--video", help="one video id instead of the channel's top long-forms")
    a = ap.parse_args()

    env, _cid = A.CHANNELS[a.channel]
    token = A.access_token(env)
    end = date.today().isoformat()
    start = (date.today() - timedelta(days=a.days)).isoformat()

    durations = A.manifest_durations()
    if a.video:
        ids = [a.video]
    else:
        rows = A.analytics(token, start, end, "views,estimatedMinutesWatched",
                           dims="video", sort="-estimatedMinutesWatched", max_results=200)
        ids = [r[0] for r in rows if durations.get(r[0], 0) >= a.min_duration][:a.top]
    if not ids:
        print("no long-form video in the window -- nothing measured", file=sys.stderr)
        return 2

    curves = {}
    for vid in ids:
        try:
            c = curve_for(token, vid, start, end)
        except Exception as exc:  # noqa: BLE001 - one video must not blind the report
            print(f"  {vid}: curve unavailable ({exc})", file=sys.stderr)
            continue
        if c:
            curves[vid] = c
    if not curves:
        print("BLIND: no retention curve came back", file=sys.stderr)
        return 2

    print(f"{a.channel}: retention curve, {len(curves)} long-form video(s), {a.days} days, "
          f"duration >= {a.min_duration}s")
    for vid, c in curves.items():
        dur = durations.get(vid, 0)
        marks = []
        for minutes in (2, 5, 10, 20):
            if not dur or minutes * 60 > dur:
                continue
            near = min(c, key=lambda r: abs(r[0] - minutes * 60 / dur))
            marks.append(f"{minutes}min={near[1] * 100:.0f}%")
        worst = max(((c[i][1] - c[i + 1][1], c[i + 1][0]) for i in range(len(c) - 1)),
                    default=(0.0, 0.0))
        print(f"  {vid} {dur // 60:>3}min  " + "  ".join(marks)
              + f"  cliff {worst[0] * 100:.1f}pts @{worst[1] * dur / 60:.1f}min")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
