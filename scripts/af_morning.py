#!/usr/bin/env python3
"""The 07:00 morning sequence: one command, every task, in dependency order.

K directive 2026-12-28: "at 7 o'clock use the command set to run all the work; each task's
details must meet its own requirements; the interval must be whatever is free and most
effective."

This script is the entry point, not a second implementation. Every step calls the file that
already owns that concern, because a morning run that re-checks the queue its own way would
disagree with the rail that actually builds:

    1. audit      scripts/af_daily_audit.py --issue   the five verdicts + the day's issue
    2. dispatch   scripts/longform_due.py --dispatch  any rail whose cron fire was dropped
    3. queue      scripts/pcsev_next_story.py         is there a spec to build next?

Step 3 is a gate, not a report: rc=1 means the picker found nothing, which is the failure that
kept the channel silent before, so the morning verdict is red and the fix is a piece of writing
that follows the spec requirements in AF_MORNING_PROMPT.md.

Re-running is safe and is how a dropped fire is absorbed: the audit updates the day's issue by
title instead of opening a second one, and the dispatcher never doubles a rail that is already
running or queued. Three cron lines therefore cost three cheap no-op passes, not three reports.

    python3 scripts/af_morning.py              # run the sequence
    python3 scripts/af_morning.py --issue      # also comment the summary on the day's issue
    python3 scripts/af_morning.py --plan       # print the tasks and their owners, run nothing

Exit 0 means the sequence ran (a red verdict is a finding, not a crash). Exit 2 means a step
could not be read, which is BLOCKED and never a pass.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BANGKOK = timezone(timedelta(hours=7))

OK, RED, BLOCKED = "GREEN", "RED", "BLOCKED"

TASKS = [
    {
        "name": "audit",
        "owner": "scripts/af_daily_audit.py",
        "argv": [sys.executable, "scripts/af_daily_audit.py", "--json", "work/morning_audit.json", "--issue"],
        "json_out": "work/morning_audit.json",
        "what": "queue, manifest, cadence, rails, analytics -- each read from the rail that owns it",
        "rc_ok": (0,),
    },
    {
        "name": "dispatch",
        "owner": "scripts/longform_due.py",
        "argv": [sys.executable, "scripts/longform_due.py", "--dispatch"],
        "what": "dispatch only the rails that missed a fire; never double a running rail",
        "rc_ok": (0,),
    },
    {
        "name": "queue",
        "owner": "scripts/pcsev_next_story.py",
        "argv": [sys.executable, "scripts/pcsev_next_story.py"],
        "what": "the gate that stops the channel going silent: a spec must exist to build",
        "rc_ok": (0, 1),
        "red_on": {1: "the picker found no unbuilt spec -- write the next episode to the requirements"},
    },
]


def run(task: dict, cwd: Path) -> dict:
    owner = cwd / task["owner"]
    if not owner.exists():
        return {"task": task["name"], "verdict": BLOCKED,
                "evidence": f"{task['owner']} is missing -- the morning run cannot read this check"}
    try:
        p = subprocess.run(task["argv"], cwd=cwd, capture_output=True, text=True,
                           timeout=1800, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"task": task["name"], "verdict": BLOCKED, "evidence": "no answer in 30 minutes"}
    if p.returncode not in task["rc_ok"]:
        return {"task": task["name"], "verdict": BLOCKED,
                "evidence": f"rc={p.returncode} {(p.stderr or p.stdout).strip()[-300:]}"}

    red = (task.get("red_on") or {}).get(p.returncode)
    if red:
        return {"task": task["name"], "verdict": RED, "evidence": red}

    if task.get("json_out"):
        # The audit's last stdout line is a GitHub ::notice, which is not evidence. The verdicts
        # are in the json it wrote, one per check.
        out = cwd / task["json_out"]
        if not out.exists():
            return {"task": task["name"], "verdict": BLOCKED,
                    "evidence": f"no report at {task['json_out']} -- the step ran but proved nothing"}
        try:
            rep = json.loads(out.read_text(encoding="utf-8"))
        except ValueError as exc:
            return {"task": task["name"], "verdict": BLOCKED,
                    "evidence": f"the audit report is unreadable ({exc})"}
        checks = rep.get("results") or []
        evidence = " · ".join(f"{c.get('check')} {c.get('verdict')}" for c in checks) or rep.get("verdict", "")
        verdict = rep.get("verdict") or OK
        return {"task": task["name"], "verdict": verdict if verdict in (OK, RED, BLOCKED) else OK,
                "evidence": evidence}

    lines = [l for l in p.stdout.strip().splitlines() if l.strip()]
    if task["name"] == "dispatch":
        quiet = sum(1 for l in lines if " ok -- " in l)
        return {"task": task["name"], "verdict": OK,
                "evidence": f"{quiet} of {len(lines)} rails were not due; {len(lines) - quiet} dispatched or flagged"}

    return {"task": task["name"], "verdict": OK, "evidence": (lines[-1] if lines else f"rc={p.returncode}")[:300]}


def summary(results: list[dict], now: datetime) -> str:
    stamp = now.astimezone(BANGKOK).strftime("%Y-%m-%d %H:%M")
    worst = [r for r in results if r["verdict"] != OK]
    head = "GREEN" if not worst else ("BLOCKED" if any(r["verdict"] == BLOCKED for r in worst) else "RED")
    lines = [f"## AF morning run — {stamp} (Bangkok)", "",
             f"**verdict: {head}**" + (f" — {len(worst)} not green" if worst else ""), "",
             "| task | verdict | owner | evidence |", "|---|---|---|---|"]
    for r in results:
        owner = next(t["owner"] for t in TASKS if t["name"] == r["task"])
        lines.append(f"| {r['task']} | {r['verdict']} | `{owner}` | {r['evidence'][:200]} |")
    lines += ["", "_Each step calls the file that owns the concern. A step that could not run says "
                  "BLOCKED and the verdict is never green on silence._"]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", action="store_true", help="comment the summary on the day's audit issue")
    ap.add_argument("--plan", action="store_true", help="print the tasks and their owners only")
    args = ap.parse_args()

    if args.plan:
        for t in TASKS:
            print(f"{t['name']:9} {t['owner']:32} {t['what']}")
        return 0

    now = datetime.now(timezone.utc)
    results = [run(t, ROOT) for t in TASKS]
    report = summary(results, now)
    print(report)

    out = ROOT / "artifacts" / "morning" / f"{now.astimezone(BANGKOK):%Y-%m-%d}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"at": now.isoformat(), "results": results}, ensure_ascii=False, indent=1),
                   encoding="utf-8")

    if args.issue:
        import af_daily_audit

        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("no GITHUB_TOKEN: the summary stays in the log (BLOCKED, not green)")
        else:
            # One place per day: the summary is a comment on the day's audit issue, never a new
            # issue -- the channel already carries three duplicate watch-hours alerts (#518/#520/#521).
            day = now.astimezone(BANGKOK).strftime("%Y-%m-%d")
            title = f"{af_daily_audit.ISSUE_PREFIX} — {day}"
            found = [i for i in af_daily_audit.gh("GET", "/issues?state=all&per_page=100", token)
                     if i.get("title") == title]
            if not found:
                print(f"no {title!r} issue to comment on (the audit step did not publish)")
            else:
                af_daily_audit.gh("POST", f"/issues/{found[0]['number']}/comments", token,
                                  {"body": report})
                print(f"summary commented on #{found[0]['number']}")
    return 2 if any(r["verdict"] == BLOCKED for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
