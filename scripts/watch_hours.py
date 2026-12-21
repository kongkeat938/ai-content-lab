#!/usr/bin/env python3
"""The number that decides YPP: watch hours and subscribers, read from Analytics.

The Data API only gives lifetime view counts; the goal (K: 1,000 subs + 4,000 long-form
watch-hours) lives in the YouTube Analytics API, which the refresh tokens can read
(measured 2026-12-21: ch1 241.9 h, ch2 332.4 h, ch3 187.7 h, ch4 14.1 h since 2026-11-01).

    python3 scripts/watch_hours.py            # print the table
    python3 scripts/watch_hours.py --write    # also update content/analytics_ledger.json
                                              # and docs/ANALYTICS.md

The ledger is a counter with an invariant: hours and subs may only rise. A snapshot that
falls is an error, not a data point.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ai_label  # noqa: E402

LEDGER = os.path.join(ROOT, "content", "analytics_ledger.json")
DOC = os.path.join(ROOT, "docs", "ANALYTICS.md")
GOAL_HOURS, GOAL_SUBS = 4000, 1000
WINDOW = 28  # the run-rate window, in days


def client(refresh: str):
    creds = Credentials(None, refresh_token=refresh,
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"],
                        client_secret=os.environ["YT_CLIENT_SECRET"])
    return build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)


def query(an, start: str, end: str, metrics: str) -> dict:
    r = an.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                           metrics=metrics).execute()
    cols = [c["name"] for c in r["columnHeaders"]]
    row = (r.get("rows") or [[0] * len(cols)])[0]
    return dict(zip(cols, row))


def eta_days(done: float, rate_per_day: float, goal: float) -> float | None:
    """Days left at the current rate; None when the rate is zero or negative."""
    if rate_per_day <= 0:
        return None
    return max(0.0, (goal - done) / rate_per_day)


def measure(slug: str, refresh: str, today: date) -> dict:
    an = client(refresh)
    start = "2025-06-01"
    life = query(an, start, today.isoformat(),
                 "estimatedMinutesWatched,views,subscribersGained")
    win_start = (today - timedelta(days=WINDOW - 1)).isoformat()
    win = query(an, win_start, today.isoformat(),
                "estimatedMinutesWatched,views,subscribersGained,subscribersLost,"
                "averageViewDuration,averageViewPercentage")
    hours = life["estimatedMinutesWatched"] / 60
    hours_win = win["estimatedMinutesWatched"] / 60
    rate = hours_win / WINDOW
    subs_win = win["subscribersGained"] - win.get("subscribersLost", 0)
    return {"channel": slug, "hours": round(hours, 1), "views": int(life["views"]),
            "hours_window": round(hours_win, 1), "hours_per_day": round(rate, 2),
            "days_to_goal": (round(eta_days(hours, rate, GOAL_HOURS)) if rate else None),
            "subs_gained": int(life["subscribersGained"]),
            "subs_window": int(subs_win),
            "subs_per_day": round(subs_win / WINDOW, 2),
            # Retention is the lever: measured 2026-12-21, a view lasts ~36 s on ch1/ch2,
            # so reach is not the constraint -- the first half-minute is.
            "avg_view_s": round(win.get("averageViewDuration", 0), 1),
            "avg_view_pct": round(win.get("averageViewPercentage", 0), 1),
            "days_to_subs": (round(eta_days(0, subs_win / WINDOW, GOAL_SUBS))
                             if subs_win > 0 else None)}


def load_ledger() -> dict:
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER, encoding="utf-8"))
    return {"snapshots": []}


def check_monotonic(prev: dict, cur: dict) -> list:
    """Lifetime hours and subs may not fall -- a fall means the query is wrong."""
    bad = []
    for slug, row in cur.items():
        old = prev.get(slug)
        if not old:
            continue
        if row["hours"] + 0.05 < old["hours"]:
            bad.append(f"{slug}: hours fell {old['hours']} -> {row['hours']}")
        if row["subs_gained"] + 0.5 < old["subs_gained"]:
            bad.append(f"{slug}: subs gained fell {old['subs_gained']} -> {row['subs_gained']}")
    return bad


def write_doc(rows: list, stamp: str) -> None:
    lines = ["# ANALYTICS — the YPP counter", "",
             f"Measured from the YouTube Analytics API at {stamp} (UTC). "
             f"Goal per channel: {GOAL_SUBS:,} subs + {GOAL_HOURS:,} long-form watch-hours "
             f"in 12 months. Run rate = last {WINDOW} days.", "",
             "| channel | watch hours | h/day | days to 4,000 h | subs gained | subs/day "
             "| days to 1,000 | views | avg view |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        d1 = f"{r['days_to_goal']:,}" if r["days_to_goal"] is not None else "not moving"
        d2 = f"{r['days_to_subs']:,}" if r["days_to_subs"] is not None else "not moving"
        lines.append(f"| {r['channel']} | {r['hours']:,.1f} | {r['hours_per_day']:.2f} | {d1} "
                     f"| {r['subs_gained']:,} | {r['subs_per_day']:.2f} | {d2} | {r['views']:,} "
                     f"| {r['avg_view_s']:.0f} s ({r['avg_view_pct']:.0f}%) |")
    tot = sum(r["hours"] for r in rows)
    lines += ["", f"All four channels together: {tot:,.1f} watch hours.", ""]
    open(DOC, "w", encoding="utf-8").write("\n".join(lines))


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description="read watch hours and subs from Analytics")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    today = date.today()
    rows = []
    for slug, env, refresh in ai_label.channels():
        try:
            rows.append(measure(slug, refresh, today))
        except Exception as e:  # a channel whose token lost the analytics scope
            print(f"{slug}: FAILED {str(e)[:100]}")
            rows.append({"channel": slug, "hours": 0.0, "views": 0, "hours_window": 0.0,
                         "hours_per_day": 0.0, "days_to_goal": None, "subs_gained": 0,
                         "subs_window": 0, "subs_per_day": 0.0, "days_to_subs": None,
                         "avg_view_s": 0.0, "avg_view_pct": 0.0})
    for r in rows:
        print(f"{r['channel']}: {r['hours']:8,.1f} h  {r['hours_per_day']:5.2f} h/day  "
              f"subs+{r['subs_gained']:5}  ({r['subs_per_day']:4.2f}/day)  "
              f"views {r['views']:,}  avg {r['avg_view_s']:.0f}s "
              f"({r['avg_view_pct']:.0f}%)")
    if not a.write:
        return 0
    doc = load_ledger()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    prev = {s["channel"]: s for s in (doc["snapshots"][-1]["channels"]
                                      if doc["snapshots"] else [])}
    bad = check_monotonic(prev, {r["channel"]: r for r in rows})
    if bad:
        for b in bad:
            print("FAIL " + b)
        return 2
    doc["snapshots"].append({"at": stamp, "channels": rows})
    doc["snapshots"] = doc["snapshots"][-400:]
    json.dump(doc, open(LEDGER, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    write_doc(rows, stamp)
    print(f"wrote {LEDGER} and {DOC}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
