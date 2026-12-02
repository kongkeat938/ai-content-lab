#!/usr/bin/env python3
"""Keep the long-form engine fed when GitHub's clock drops a build.

Measured 2026-11-29: `night-compilation` is the only rail that makes long-form
video, it is driven by its own Mon/Wed/Fri cron, and that cron stopped firing
after 2026-11-20 -- three scheduled builds were skipped while a hand-dispatched
run on 11-28 kept `health.py` green. The dispatcher pair (watchdog + foreman)
that used to backfill was retired on 2026-11-29, so nothing noticed.

This is the smallest thing that notices: every 6 h it reads the rail's own run
history and dispatches one build if the last success is older than a cadence
window. It does nothing when a build is already running or queued, so it cannot
pile runs up, and it does nothing while the rail is on time.

    python3 scripts/longform_due.py                # report only
    python3 scripts/longform_due.py --dispatch     # dispatch if due (the rail does this)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "kongkeat938/ai-content-lab")
TOKEN = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
         or os.environ.get("KONGKEAT_GH_TOKEN"))
TARGET = "night-compilation"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "night-compilation.yml")
# Fallback only: used when the workflow's cron cannot be read. The real rule is
# the calendar -- a build is due when a scheduled fire came and went without one.
WINDOW_H = 84.0
# A fire that produces no run within this long is treated as lost. Covers cron
# lateness plus queue time; a build that started is `running`, so it cannot be
# dispatched twice.
GRACE_MIN = 90


def _field(spec: str, lo: int, hi: int) -> set[int]:
    """One cron field as the set of values it fires on ("*", "1-5", "1,3,5")."""
    out: set[int] = set()
    for part in spec.split(","):
        if part == "*":
            out |= set(range(lo, hi + 1))
        elif "-" in part:
            a, b = part.split("-", 1)
            out |= set(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def crons(path: str = WORKFLOW) -> list[tuple[set[int], set[int], set[int]]]:
    """(days of week, hours, minutes) for every `- cron:` line in the workflow.

    Read from the rail itself, so changing the cadence cannot leave a stale
    window behind: measured 2026-12-02, the rail went to Mon-Fri and a fixed
    84-hour window would only have noticed a lost weekday build two days later.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return []
    out = []
    for m in re.finditer(r'-\s*cron:\s*"([^"]+)"', text):
        parts = m.group(1).split()
        if len(parts) != 5:
            continue
        minute, hour, _dom, _mon, dow = parts
        if dow == "*":
            days = set(range(7))
        elif dow == "7":
            days = {0}
        else:
            days = {d % 7 for d in _field(dow, 0, 7)}
        out.append((days, _field(hour, 0, 23), _field(minute, 0, 59)))
    return out


def next_fire(after: datetime, table: list[tuple[set[int], set[int], set[int]]]
              ) -> datetime | None:
    """The first scheduled fire strictly after `after` (UTC), or None."""
    if not table:
        return None
    start = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for step in range(0, 8 * 24 * 60):
        t = start + timedelta(minutes=step)
        for days, hours, minutes in table:
            if t.isoweekday() % 7 in days and t.hour in hours and t.minute in minutes:
                return t
    return None


def should_dispatch(last_success: datetime | None, now: datetime,
                    running: bool, table: list | None = None,
                    window_h: float = WINDOW_H, grace_min: float = GRACE_MIN
                    ) -> tuple[bool, str]:
    if running:
        return False, "a build is already running or queued"
    if last_success is None:
        return True, "no successful build on record"
    nxt = next_fire(last_success, table if table is not None else crons())
    if nxt is not None:
        if now > nxt + timedelta(minutes=grace_min):
            return True, (f"the fire at {nxt:%Y-%m-%d %H:%M}Z produced no build "
                          f"({grace_min:.0f} min grace)")
        return False, f"next fire {nxt:%Y-%m-%d %H:%M}Z is not due yet"
    age_h = (now - last_success).total_seconds() / 3600
    if age_h > window_h:
        return True, f"last success {age_h:.1f} h ago (window {window_h:.0f} h)"
    return False, f"last success {age_h:.1f} h ago, inside the {window_h:.0f} h window"


def _gh(path: str) -> dict:
    req = urllib.request.Request(f"https://api.github.com{path}",
                                 headers={"Authorization": f"token {TOKEN}",
                                          "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as fh:
        return json.load(fh)


def _workflow_id() -> int:
    for w in _gh(f"/repos/{REPO}/actions/workflows?per_page=100").get("workflows", []):
        if w.get("name") == TARGET:
            return int(w["id"])
    raise SystemExit(f"{TARGET} is not a workflow in {REPO}")


def _state(wid: int) -> tuple[datetime | None, bool]:
    runs = _gh(f"/repos/{REPO}/actions/workflows/{wid}/runs?per_page=20").get("workflow_runs", [])
    running = any(r.get("status") in ("in_progress", "queued") for r in runs)
    last = next((r for r in runs if r.get("conclusion") == "success"), None)
    when = (datetime.fromisoformat(last["created_at"].replace("Z", "+00:00"))
            if last else None)
    return when, running


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dispatch", action="store_true",
                    help="dispatch one build when the rail is due (default: report only)")
    args = ap.parse_args()

    if not TOKEN:
        print("no GitHub token: cannot read the rail")
        return 2
    wid = _workflow_id()
    last, running = _state(wid)
    due, why = should_dispatch(last, datetime.now(timezone.utc), running)
    print(f"{TARGET}: {'DUE' if due else 'ok'} -- {why}")
    if not (due and args.dispatch):
        return 0

    body = json.dumps({"ref": "main"}).encode()
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/actions/workflows/{wid}/dispatches",
        data=body, method="POST",
        headers={"Authorization": f"token {TOKEN}",
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30):
        print(f"dispatched one {TARGET} build")
    return 0


if __name__ == "__main__":
    sys.exit(main())
