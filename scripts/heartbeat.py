#!/usr/bin/env python3
"""Wake the rails that have gone quiet, and say how long the system has been asleep.

Measured 2026-12-03 over the previous seven days: the repo was silent for 83.6 of 168
hours -- half the week -- in 23 separate silences, the longest 8.07 hours. GitHub drops
scheduled fires and there is no process that notices. This is that process.

It reads each rail's declared cadence, looks at its last run, and dispatches it when it
is overdue. Every dispatch is recorded, so the same silence cannot be re-dispatched in
a loop.

    python3 scripts/heartbeat.py            # report only
    python3 scripts/heartbeat.py --dispatch # dispatch what is overdue
    python3 scripts/heartbeat.py --json /tmp/hb.json
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "kongkeat938/ai-content-lab")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""

# (workflow file, hours it may stay silent, why it matters)
RAILS = [
    ("publish-shorts.yml", 9, "the Shorts upload"),
    ("rail-due.yml", 3, "the backfill for a dropped fire"),
    ("publish-batch.yml", 4, "the long-form upload"),
    ("motion-rail.yml", 26, "the story motion"),
    ("genx-longform.yml", 26, "the genx build"),
    ("night-compilation.yml", 26, "the dharma build"),
    ("watch-hours.yml", 26, "the only measurement of YPP progress"),
    ("progress.yml", 26, "the page K reads"),
    ("counter-ledger.yml", 26, "the invariant counter"),
    ("sync-upload-log.yml", 26, "manifest truth"),
    # The AI disclosure debt (381 clips at 2026-12-22): nothing else pays it, and a
    # silent night is a night the directive is unmet.
    ("ai-label.yml", 26, "the AI disclosure backfill"),
    # Added 2026-12-03: the hourly view counts were built and then never listed here, so nothing
    # woke them and they sat silent for 3.6 h while every other rail was watched.
    ("pcsev-hourly.yml", 3, "the hourly view counts"),
    # The ring, added 2026-12-03: the beat itself was dropped for 106 minutes and nothing noticed,
    # because the only thing that wakes rails was the rail that had stopped. brain-check completes
    # on every keepalive run and on its own hourly cron, so a stale beat is woken from either side.
    ("keepalive.yml", 1, "the heartbeat itself"),
]


# A rail paused on purpose goes here with the reason, so its silence is not a fault.
# Measured 2026-12-13: publish-shorts and rail-due were disabled by hand and the
# heartbeat called them "paused", so the Shorts feed was dead for 2.5 days while
# every beat printed green. An unexplained disable is now a fault.
DISABLED_OK: dict[str, str] = {}


def _api(path: str, tries: int = 3) -> dict:
    """One API call, retried through the connection drops this runner sees.

    Measured 2026-12-14: a single `RemoteDisconnected` on the third rail killed the
    whole beat, so /tmp/hb.json was never written and the keepalive step after it died
    with "No such file or directory" -- a missing file that hid a network blip.
    """
    req = urllib.request.Request(
        "https://api.github.com/repos/" + REPO + path,
        headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json"})
    for attempt in range(tries):
        try:
            return json.load(urllib.request.urlopen(req, timeout=30))
        except urllib.error.HTTPError as exc:
            if exc.code < 500 and exc.code != 429 or attempt == tries - 1:
                raise
        except (urllib.error.URLError, OSError) as exc:
            if attempt == tries - 1:
                raise
            print(f"  retry {attempt + 1}/{tries - 1} for {path}: {exc}", file=sys.stderr)
        time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def _workflow_states() -> dict:
    """Live GitHub state per workflow file. A `disabled_manually` rail has no clock,
    so its silence measures the pause, not the pipeline."""
    try:
        d = _api("/actions/workflows?per_page=100")
    except Exception:
        return {}
    return {w["path"].split("/")[-1]: w["state"] for w in d.get("workflows") or []}


def last_run(workflow: str, n: int = 10) -> dict | None:
    d = _api(f"/actions/workflows/{workflow}/runs?per_page={n}")
    runs = d.get("workflow_runs") or []
    return runs[0] if runs else None


def last_success(workflow: str, n: int = 10) -> dict | None:
    """The newest run that actually succeeded.

    A rail that runs on time and fails every time is not awake -- it is a rail whose
    last good run is getting older while the schedule looks healthy. Measured
    2026-12-03: publish-batch and motion-rail both failed, and a liveness-only check
    called them "ok".
    """
    d = _api(f"/actions/workflows/{workflow}/runs?per_page={n}")
    for r in d.get("workflow_runs") or []:
        if r.get("conclusion") == "success":
            return r
    return None


def hours_since(iso: str) -> float:
    t = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (datetime.datetime.now(datetime.timezone.utc) - t).total_seconds() / 3600.0


def dispatch(workflow: str) -> bool:
    req = urllib.request.Request(
        "https://api.github.com/repos/" + REPO + f"/actions/workflows/{workflow}/dispatches",
        data=json.dumps({"ref": "main"}).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=30)
        return True
    except urllib.error.HTTPError as exc:
        print(f"  dispatch failed {workflow}: {exc.code} {exc.read().decode()[:120]}")
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dispatch", action="store_true")
    ap.add_argument("--json", metavar="PATH")
    a = ap.parse_args()
    if not TOKEN:
        print("BLIND: no GITHUB_TOKEN -- cannot see or wake anything")
        return 2
    rows, asleep, failing = [], [], []
    # A failing dispatch-only rail is never retried, so a landed fix cannot clear it.
    # Compare the failed run's commit with the current HEAD: a newer commit is a fix
    # candidate, and retrying once per new commit is safe (the next run shows running).
    try:
        head_sha = _api("/commits?per_page=1")[0]["sha"]
    except Exception:
        head_sha = None
    states = _workflow_states()
    for wf, limit, why in RAILS:
        if states.get(wf) == "disabled_manually":
            if wf in DISABLED_OK:
                rows.append({"workflow": wf, "state": "disabled", "why": why})
                print(f"{'disabled':8} {wf:26} paused on purpose ({DISABLED_OK[wf]})  -- {why}")
                continue
            rows.append({"workflow": wf, "state": "disabled", "why": why})
            print(f"{'DISABLED':8} {wf:26} is disabled in GitHub, not paused on purpose  -- {why}")
            failing.append(wf)
            continue
        try:
            r = last_run(wf)
        except urllib.error.HTTPError as exc:
            rows.append({"workflow": wf, "state": f"unknown ({exc.code})"})
            asleep.append(wf)
            continue
        except Exception as exc:      # a dropped connection must not lose the beat
            print(f"  could not read {wf}: {exc}", file=sys.stderr)
            rows.append({"workflow": wf, "state": f"unknown ({type(exc).__name__})"})
            asleep.append(wf)
            continue
        if not r:
            rows.append({"workflow": wf, "state": "never run", "why": why})
            asleep.append(wf)
            continue
        h = hours_since(r["created_at"])
        try:
            ok_run = last_success(wf)
        except Exception as exc:
            print(f"  could not read the last success of {wf}: {exc}", file=sys.stderr)
            ok_run = None
        h_ok = hours_since(ok_run["created_at"]) if ok_run else None
        overdue = (h_ok if h_ok is not None else h) > limit
        state = "overdue" if overdue else "ok"
        # Any non-completed status counts as awake: GitHub reports a run waiting on
        # a concurrency group as "pending", and dispatching over it cancels it.
        if r.get("status") != "completed":
            state, overdue = "running", False
        # A rail whose newest run FAILED is failing whether or not its last success is
        # old, and "overdue" is measured from the last success -- so a rail that fails on
        # every dispatch read as overdue on every dispatch. Measured 2026-12-21: the Data
        # API quota ran out, publish-shorts exited 2 (the correct BLIND verdict), and the
        # wake loop re-dispatched it every ~2 minutes for two hours: 60 red runs, one
        # cause, no retry that could ever have helped. Running on time and failing is its
        # own state, reported and left alone; only a run that failed on an OLDER commit is
        # re-dispatched, because a landed fix can change that outcome.
        elif r.get("conclusion") == "failure":
            state, overdue = "failing", False
        rows.append({"workflow": wf, "hours_silent": round(h, 1),
                     "hours_since_success": None if h_ok is None else round(h_ok, 1),
                     "limit": limit, "state": state, "why": why})
        print(f"{state:8} {wf:26} last run {h:5.1f}h  last success "
              f"{'never' if h_ok is None else f'{h_ok:5.1f}h'} (limit {limit}h)  -- {why}")
        if state == "failing":
            # One retry per new commit, and never more than one an hour: measured
            # 2026-12-22, the rails committed every couple of minutes, so "HEAD moved"
            # was always true and a failing rail was woken on every beat.
            retry = bool(head_sha and r.get("head_sha") and r["head_sha"] != head_sha
                         and h >= 1.0)
            if retry and a.dispatch and dispatch(wf):
                rows[-1]["state"] = "woke"
                print(f"         {wf} failed on an older commit; HEAD moved -> re-dispatched")
            else:
                failing.append(wf)
                print(f"         {wf} ran and FAILED -- needs a fix, not a retry")
        elif overdue:
            asleep.append(wf)
            if a.dispatch and dispatch(wf):
                rows[-1]["state"] = "woke"
                print(f"         woke {wf}")
    if asleep:
        print(f"\n{len(asleep)} rail(s) asleep: {', '.join(asleep)}")
    if failing:
        print(f"{len(failing)} rail(s) failing: {', '.join(failing)}")
    if not asleep and not failing:
        print("\nevery rail is within its cadence")
    if a.json:
        json.dump({"measured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                   "rails": rows, "asleep": asleep, "failing": failing},
                  open(a.json, "w"), ensure_ascii=False, indent=2)
    return 1 if (asleep or failing) else 0


if __name__ == "__main__":
    sys.exit(main())
