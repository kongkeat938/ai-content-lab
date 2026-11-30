#!/usr/bin/env python3
"""Did the CTA comment send anyone to the long-forms? Read this, not a guess.

Two things the first version got wrong, both measured on 2026-11-30:

  * It counted only SHORTS as a source. A click on a link inside a comment is
    not a Shorts-feed impression, so the one source it watched could never
    move.
  * It treated an empty window as zero traffic. Analytics had no rows at all
    past 2026-11-27, so a window ending 11-29 looked like "everyone ignored
    us" when the data simply did not exist yet.

The window now ends at the last day that actually has rows, and a window with
no post-comment day is BLIND rather than a verdict. Any traffic on any of the
five long-forms counts, with the source named so the next move can be chosen.

    python3 scripts/measure_d10.py            # dharma
    python3 scripts/measure_d10.py --json

Exit codes: 0 = traffic arrived (pipe works), 3 = data exists and is zero
(do not backfill), 2 = BLIND (no usable data, or the query itself failed).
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

BASELINE = {"dharma": "content/baseline_dharma_20261126.json",
            "genx": "content/baseline_genx_20261126.json",
            "kongkeat-story": "content/baseline_kongkeat_20261126.json"}
CHANNEL_ID = {"dharma": "UCM3QO5L_pmj34n1JVlbhh-w",
              "genx": "UCI6EfsgM1HNjrYarvigxyrQ",
              "kongkeat-story": "UC7gCIu4G_7QCEJ8hJ-34zoQ"}


def shorts_before(value) -> int:
    """SHORTS views already on record, whichever shape the baseline stored."""
    if isinstance(value, dict):
        return int(value.get("SHORTS") or 0)
    if isinstance(value, (int, float)):
        return int(value)
    return 0


def data_days(yta, start: str, end: str) -> list[str] | None:
    """Days that have rows at all; None when the query itself failed."""
    from googleapiclient.errors import HttpError
    try:
        r = yta.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                                metrics="views", dimensions="day").execute()
    except HttpError as exc:
        print(f"BLIND: day query failed HTTP {exc.resp.status}", file=sys.stderr)
        return None
    return [row[0] for row in r.get("rows", [])]


def sources_for(yta, video_id: str, start: str, end: str) -> dict | None:
    from googleapiclient.errors import HttpError
    try:
        r = yta.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                                metrics="views", dimensions="insightTrafficSourceType",
                                filters=f"video=={video_id}").execute()
    except HttpError as exc:
        print(f"BLIND: {video_id} query failed HTTP {exc.resp.status}", file=sys.stderr)
        return None
    return {row[0]: row[1] for row in r.get("rows", [])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slug", default="dharma", choices=list(BASELINE))
    ap.add_argument("--baseline")
    ap.add_argument("--end", help="last day to ask for (default: yesterday)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    path = args.baseline or os.path.join(ROOT, BASELINE[args.slug])
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    top = doc.get("d10_top5_longforms") or []
    if not top:
        print(f"refusing: {path} has no d10_top5_longforms", file=sys.stderr)
        return 2

    start = (doc.get("test_comment") or {}).get("posted_utc", "")[:10] or "2026-11-01"
    end = args.end or (dt.date.today() - dt.timedelta(days=1)).isoformat()
    if start > end:
        print(f"BLIND: window {start}..{end} is empty (start is after end)", file=sys.stderr)
        return 2

    import yt_auth
    from googleapiclient.discovery import build
    yt_auth.TOKEN_PATH = os.path.expanduser(f"~/.config/content-lab/yt_token_{args.slug}.json")
    creds = yt_auth.load_credentials(CHANNEL_ID[args.slug])
    yta = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)

    days = data_days(yta, start, end)
    if days is None:
        return 2
    if not days:
        print(f"BLIND: no analytics rows at all in {start}..{end} -- not a zero, no data",
              file=sys.stderr)
        return 2
    last = max(days)
    if last <= start:
        print(f"BLIND: data stops on {last}, the day the comment was posted ({start}); "
              "no day after it exists yet", file=sys.stderr)
        return 2

    rows, blind = [], False
    for item in top:
        vid = item["video_id"]
        src = sources_for(yta, vid, start, last)
        if src is None:
            blind = True
            continue
        rows.append({"video_id": vid, "title": item.get("title", ""),
                     "lifetime_views": item.get("views", 0),
                     "shorts_before": shorts_before(item.get("shorts_feed_views")),
                     "views": sum(src.values()), "sources": src})

    gained = [r for r in rows if r["views"] > 0]
    verdict = ("BLIND" if blind else
               (f"PIPE WORKS: {len(gained)} of {len(rows)} long-forms gained views"
                if gained else
                f"ALL ZERO: none of {len(rows)} long-forms gained a view in {start}..{last}"))
    code = 2 if blind else (0 if gained else 3)

    if args.json:
        print(json.dumps({"slug": args.slug, "window": [start, last], "rows": rows,
                          "verdict": verdict, "exit": code}, ensure_ascii=False, indent=1))
        return code

    print(f"D10 {args.slug} · window {start}..{last} (last day with data)")
    print(f"{'video':14} {'lifetime':>9} {'window':>7}  sources")
    for r in rows:
        srcs = " · ".join(f"{k}={v}" for k, v in
                          sorted(r["sources"].items(), key=lambda kv: -kv[1])) or "-"
        print(f"{r['video_id']:14} {r['lifetime_views']:>9} {r['views']:>7}  {srcs}")
    print()
    print(verdict)
    return code


if __name__ == "__main__":
    sys.exit(main())
