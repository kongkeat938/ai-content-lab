#!/usr/bin/env python3
"""The one number the YPP gate is scored on: watch hours on the PCSEV long-form channel.

The lane's steer metric is watch-hours/week, and until now it was "unknown": the
reception ledgers grade Shorts, and nothing read Analytics for the long-form channel.
This asks the Analytics API (its own quota, separate from the Data API the uploader
spends) for the last 28 days and writes docs/pcsev_stats.json.

    python3 scripts/pcsev_stats.py            # needs YT_CLIENT_ID/SECRET/YT_CH4_REFRESH_TOKEN

No token -> a BLOCKED record is written and the exit code stays 0, so a stats step can
never fail a build; the file says why instead of going quiet.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "pcsev_stats.json"
CHANNEL = "PCSEV"
YPP_HOURS = 4000
YPP_SUBS = 1000
METRICS = "estimatedMinutesWatched,views,subscribersGained,subscribersLost"


def access_token(client_id: str, client_secret: str, refresh: str) -> str:
    body = urllib.parse.urlencode({"client_id": client_id, "client_secret": client_secret,
                                   "refresh_token": refresh, "grant_type": "refresh_token"})
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=body.encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as fh:
        return json.load(fh)["access_token"]


def report_url(days: int, today: date | None = None) -> str:
    end = today or datetime.now(timezone.utc).date()
    start = end - timedelta(days=days)
    q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": str(start),
                                "endDate": str(end), "metrics": METRICS, "dimensions": "day"})
    return "https://youtubeanalytics.googleapis.com/v2/reports?" + q


def summarize(rows: list[list]) -> dict:
    """Rows are [day, minutes, views, subsGained, subsLost] in the order of METRICS."""
    minutes = sum(int(r[1] or 0) for r in rows)
    views = sum(int(r[2] or 0) for r in rows)
    gained = sum(int(r[3] or 0) for r in rows)
    lost = sum(int(r[4] or 0) for r in rows)
    return {"minutes_watched": minutes, "hours_watched": round(minutes / 60, 1),
            "views": views, "subs_gained": gained, "subs_lost": lost,
            "days_with_data": len(rows)}


def main(argv: list[str]) -> int:
    days = int(argv[1]) if len(argv) > 1 else 28
    cid, sec, ref = (os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_CH4_REFRESH_TOKEN"))
    out = {"generated_at": datetime.now(timezone.utc).isoformat(), "channel": CHANNEL,
           "window_days": days, "ypp": {"need_hours": YPP_HOURS, "need_subs": YPP_SUBS}}
    if not (cid and sec and ref):
        out.update(status="blocked", reason="no YT_CLIENT_ID/YT_CLIENT_SECRET/YT_CH4_REFRESH_TOKEN")
    else:
        try:
            token = access_token(cid, sec, ref)
            req = urllib.request.Request(report_url(days), headers={"Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(req, timeout=40) as fh:
                doc = json.load(fh)
            out.update(status="ok", **summarize(doc.get("rows") or []))
            out["hours_to_ypp"] = round(max(0.0, YPP_HOURS - out["hours_watched"]), 1)
        except urllib.error.HTTPError as e:
            out.update(status="blocked", reason=f"analytics HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
            out.update(status="blocked", reason=f"{type(e).__name__}: {e}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if out["status"] == "ok":
        print(f"{CHANNEL}: {out['hours_watched']} watch-hours in {days}d "
              f"({out['hours_to_ypp']}h to YPP), {out['views']} views, +{out['subs_gained']}/-{out['subs_lost']} subs")
    else:
        print(f"BLOCKED — {out['reason']} (written to {OUT})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
