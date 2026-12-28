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
        "report_argv": [sys.executable, "scripts/longform_due.py"],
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


# Tasks 4-11 of AF_MORNING_PROMPT.md are real, and this runner cannot execute them: each is
# owned by another clock (its own cron) or by the private brain repo. Printing them is the
# difference between "the other rails ran" and "nobody looked" -- measured 2026-12-28, when the
# hand-run summary showed three green rows and read as if every task had been checked.
NOT_HERE = [
    ("build", ".github/workflows/pcsev-af.yml", "own cron; dispatch is task 2"),
    ("publish", ".github/workflows/pcsev-drain.yml", "own cron, every 3 h"),
    ("reach", ".github/workflows/analytics.yml", "own cron; the audit reads its ledger"),
    ("covers/shelves", ".github/workflows/covers-daily.yml", "own cron"),
    ("scope", "AF-DESIGN-CLAIMS.md", "a rule, not a job -- checked by review"),
    ("cash lane", "tools/af_revenue_verify.py", "lives in AX_MASTER_BRAIN (private)"),
    ("trade lane", "tools/af_trade_heartbeat.py", "lives in AX_MASTER_BRAIN (private)"),
    ("brain half", "tools/af_eval.py", "AX_MASTER_BRAIN is not readable from here"),
]

# 06:30-10:30 Bangkok: the only hours in which this command may start work by itself. Outside
# them it reports and plans instead of dispatching, because a session that pastes the command at
# noon was starting renders (measured 2026-12-28 17:21 Bangkok: watch-hours + pcsev-short-af).
LIVE_WINDOW = (6 * 60 + 30, 10 * 60 + 30)


def in_live_window(now: datetime) -> bool:
    bangkok = now.astimezone(BANGKOK)
    minutes = bangkok.hour * 60 + bangkok.minute
    return LIVE_WINDOW[0] <= minutes <= LIVE_WINDOW[1]


def run(task: dict, cwd: Path, dispatch: bool = True) -> dict:
    owner = cwd / task["owner"]
    if not owner.exists():
        return {"task": task["name"], "verdict": BLOCKED,
                "evidence": f"{task['owner']} is missing -- the morning run cannot read this check"}
    argv = task["argv"] if dispatch or "report_argv" not in task else task["report_argv"]
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                           timeout=1800, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"task": task["name"], "verdict": BLOCKED, "evidence": "no answer in 30 minutes"}
    if p.returncode not in task["rc_ok"]:
        return {"task": task["name"], "verdict": BLOCKED,
                "evidence": f"rc={p.returncode} {(p.stderr or p.stdout).strip()[-300:]}"}

    # A Python traceback also exits 1, so rc alone cannot tell "the queue is empty" from "the
    # owner crashed" -- and calling a crash an empty queue sends the reader to write a spec when
    # the manifest was unreadable. The traceback is the discriminator.
    if "Traceback (most recent call last)" in (p.stderr or ""):
        return {"task": task["name"], "verdict": BLOCKED,
                "evidence": f"the owner crashed (rc={p.returncode}): "
                            f"{(p.stderr or '').strip().splitlines()[-1][:240]}"}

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
        # Counting lines and calling the rest "dispatched" was a claim nothing verified: in
        # report-only mode nothing is dispatched, and a rail that refused to spin is not a
        # dispatch either. Count each outcome the dispatcher actually prints.
        went = [l for l in lines if l.startswith("dispatched one ")]
        due = [l for l in lines if ": DUE" in l]
        held = [l for l in lines if "refusing to spin" in l or "backing off" in l
                or "not spending a render" in l or "STALE run" in l or "cancelled stale run" in l]
        quiet = [l for l in lines if ": ok -- " in l or ": skip -- " in l]
        mode = "dispatched" if dispatch or "report_argv" not in task else "report only"
        return {"task": task["name"], "verdict": OK,
                "evidence": f"{len(went)} dispatched · {len(due) - len(went) - len(held)} due · "
                            f"{len(held)} held by a guard · {len(quiet)} not due ({mode})"}

    return {"task": task["name"], "verdict": OK, "evidence": (lines[-1] if lines else f"rc={p.returncode}")[:300]}


def summary(results: list[dict], now: datetime, note: str = "") -> str:
    stamp = now.astimezone(BANGKOK).strftime("%Y-%m-%d %H:%M")
    owners = {t["name"]: t["owner"] for t in TASKS}
    worst = {r["verdict"] for r in results if r["verdict"] != OK}
    # A BLOCKED and a RED are different facts (could not read vs read and bad). Naming only one
    # hides the other, so both are named.
    head = ("GREEN" if not worst else "+".join(v for v in (BLOCKED, RED) if v in worst))
    lines = [f"## AF morning run — {stamp} (Bangkok)", "",
             f"**verdict: {head}**" + (f" — {len(worst)} not green" if worst else "")
             + (f" · {note}" if note else ""), "",
             "| task | verdict | owner | evidence |", "|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['task']} | {r['verdict']} | `{owners.get(r['task'], '?')}` | "
                     f"{r['evidence'][:200]} |")
    lines += ["", "**not run from this repo (each has its own clock or lives in the private brain):**", "",
              "| task | owner | why it is not in this run |", "|---|---|---|"]
    for name, owner, why in NOT_HERE:
        lines.append(f"| {name} | `{owner}` | {why} |")
    lines += ["", "_Each step calls the file that owns the concern. A step that could not run says "
                  "BLOCKED and the verdict is never green on silence._"]
    return "\n".join(lines)


def same_report(previous: str, current: str) -> bool:
    """True when two summaries carry the same verdicts and evidence, ignoring the stamp.

    The sequence runs up to four times a morning and each fire commented again, so the same
    report landed on the day's issue four times. A fire that proves the same thing is not news.
    """
    def body(text: str) -> list[str]:
        out = []
        for line in text.splitlines():
            if not line.strip() or line.startswith("## AF morning run —") or "not news" in line:
                continue
            # The header note ("report only", "dry run") says how the fire ran, not what it found.
            out.append(line.split(" · ", 1)[0])
        return out
    return body(previous) == body(current)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", action="store_true", help="comment the summary on the day's audit issue")
    ap.add_argument("--plan", action="store_true", help="print the tasks and their owners only")
    ap.add_argument("--dry-run", action="store_true",
                    help="read everything, dispatch nothing, comment nowhere")
    args = ap.parse_args()

    if args.plan:
        for t in TASKS:
            print(f"{t['name']:9} {t['owner']:32} {t['what']}")
        for name, owner, why in NOT_HERE:
            print(f"{name:9} {owner:32} not run here: {why}")
        return 0

    now = datetime.now(timezone.utc)
    live = in_live_window(now) and not args.dry_run
    note = "" if live else (f"report only ({now.astimezone(BANGKOK):%H:%M} Bangkok is outside "
                            f"06:30-10:30) -- nothing was dispatched")
    if args.dry_run:
        note = "dry run -- nothing was dispatched and nothing was commented"
    results = [run(t, ROOT, dispatch=live) for t in TASKS]
    report = summary(results, now, note)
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
                number = found[0]["number"]
                said = [c.get("body") or "" for c in
                        af_daily_audit.gh("GET", f"/issues/{number}/comments?per_page=100", token)]
                if said and same_report(said[-1], report):
                    print(f"#{number} already carries this report -- no second comment")
                else:
                    af_daily_audit.gh("POST", f"/issues/{number}/comments", token, {"body": report})
                    print(f"summary commented on #{number}")
    return 2 if any(r["verdict"] == BLOCKED for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
