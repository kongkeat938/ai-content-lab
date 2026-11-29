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
import sys
import urllib.request
from datetime import datetime, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "kongkeat938/ai-content-lab")
TOKEN = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
         or os.environ.get("KONGKEAT_GH_TOKEN"))
TARGET = "night-compilation"
# Fri 02:17 -> Mon 02:17 is the longest real gap (72 h) plus a build that may take
# its full 330-minute timeout; 84 h clears that and still catches one lost build.
WINDOW_H = 84.0


def should_dispatch(last_success: datetime | None, now: datetime,
                    running: bool, window_h: float = WINDOW_H) -> tuple[bool, str]:
    if running:
        return False, "a build is already running or queued"
    if last_success is None:
        return True, "no successful build on record"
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
