#!/usr/bin/env python3
"""The 07:00 sequence must call the owners, in order, and never pass on silence.

K directive 2026-12-28: one command at 07:00 runs every task, each task to its own
requirements, on an interval that is free and effective. Two things can rot:

  * the ORDER (a queue gate that runs before the audit reports a stale queue),
  * the OWNERS (a renamed script leaves the morning run green on a step that never ran).

So this test pins the order, pins that every owner file exists, proves a missing owner is
BLOCKED rather than green, and reads AF_MORNING_PROMPT.md to check it still names every task
and every file it tells a reader to run.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, HERE)

import af_morning  # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


names = [t["name"] for t in af_morning.TASKS]
check(names == ["audit", "dispatch", "queue"],
      f"the order is audit -> dispatch -> queue ({' -> '.join(names)})")

for t in af_morning.TASKS:
    check((ROOT / t["owner"]).exists(), f"{t['name']} owner exists: {t['owner']}")

# A missing owner must be BLOCKED. Green on a step that never ran is the defect this guards.
with tempfile.TemporaryDirectory() as tmp:
    ghost = dict(af_morning.TASKS[0])
    ghost["name"] = "ghost"
    ghost["owner"] = "scripts/does_not_exist.py"
    r = af_morning.run(ghost, Path(tmp))
    check(r["verdict"] == af_morning.BLOCKED, f"a missing owner is BLOCKED, not green ({r['evidence'][:40]})")

# REGRESSION 2026-12-28: a first version of run() returned BLOCKED for every dispatch, because the
# rc check ended up nested inside the dispatch branch. A step that passed must be GREEN.
with tempfile.TemporaryDirectory() as tmp:
    passing = {"name": "dispatch", "owner": "scripts/af_morning.py",
               "argv": [sys.executable, "-c", "print('all rails looked at')"],
               "what": "stub", "rc_ok": (0,)}
    r = af_morning.run(passing, ROOT)
    check(r["verdict"] == af_morning.OK, f"rc=0 with output is GREEN, not BLOCKED ({r['verdict']})")
    failing = dict(passing, argv=[sys.executable, "-c", "raise SystemExit(3)"])
    r = af_morning.run(failing, ROOT)
    check(r["verdict"] == af_morning.BLOCKED, f"an unexpected rc is BLOCKED ({r['verdict']})")

# The summary must carry every task and must not soften a red into green.
report = af_morning.summary(
    [{"task": "audit", "verdict": "GREEN", "evidence": "ok"},
     {"task": "dispatch", "verdict": "GREEN", "evidence": "ok"},
     {"task": "queue", "verdict": "RED", "evidence": "no unbuilt spec"}],
    __import__("datetime").datetime(2026, 12, 28, 0, 0, tzinfo=__import__("datetime").timezone.utc))
check("verdict: RED" in report and "| queue | RED |" in report, "a red task makes the verdict red")
check("07:00" in report, "the header is stamped in Bangkok time (07:00 at 00:00Z)")

green = af_morning.summary([{"task": t, "verdict": "GREEN", "evidence": "ok"} for t in names],
                           __import__("datetime").datetime(2026, 12, 28, 0, 0,
                                                           tzinfo=__import__("datetime").timezone.utc))
check("verdict: GREEN" in green, "all-green reports GREEN")

# The prompt file is the other half of the directive: it must still describe these tasks.
doc = (ROOT / "AF_MORNING_PROMPT.md").read_text(encoding="utf-8")
for t in af_morning.TASKS:
    check(t["owner"] in doc, f"AF_MORNING_PROMPT.md names {t['owner']}")
for cmd in ("scripts/af_morning.py", "scripts/pcsev_next_story.py", "test_af_longform_specs.py"):
    check(cmd in doc, f"AF_MORNING_PROMPT.md names the command {cmd}")
check("BLOCKED" in doc, "AF_MORNING_PROMPT.md keeps the BLOCKED rule")
check("7.5 kHz" in doc, "AF_MORNING_PROMPT.md carries the audio requirement the 2026-12-28 fix set")

# The clock: four fires, because cron drops them, and one concurrency group so they cannot overlap.
yaml_text = (ROOT / ".github" / "workflows" / "morning-run.yml").read_text(encoding="utf-8")
crons = re.findall(r'cron:\s*"([^"]+)"', yaml_text)
check(len(crons) == 4, f"morning-run.yml has four chances at the day ({crons})")
check("0 0 * * *" in crons, "one of them is 00:00Z = 07:00 Bangkok")
check("group: morning-run" in yaml_text, "one concurrency group, so two fires never overlap")
check("cancel-in-progress: false" in yaml_text,
      "a fire in progress is never cancelled (a cancelled render costs the full 45 minutes)")


# MEASURED 2026-12-28 17:21 Bangkok: pasting the morning command in an afternoon session
# dispatched watch-hours and pcsev-short-af (a 45-minute render class). The command may only
# start work inside 06:30-10:30 Bangkok; outside it reports and dispatches nothing.
import datetime as _dt  # noqa: E402
_BK = _dt.timezone(_dt.timedelta(hours=7))
def _at(h, m): return _dt.datetime(2026, 12, 28, h, m, tzinfo=_BK)
check(af_morning.in_live_window(_at(7, 5)), "07:05 Bangkok is inside the live window")
check(not af_morning.in_live_window(_at(17, 21)), "17:21 Bangkok is outside it (the measured case)")
check(not af_morning.in_live_window(_at(6, 29)), "06:29 is still outside")
check(not af_morning.in_live_window(_at(10, 31)), "10:31 is outside again")
dispatch_task = next(t for t in af_morning.TASKS if t["name"] == "dispatch")
check("--dispatch" not in dispatch_task["report_argv"],
      "outside the window the dispatcher is called without --dispatch, so it only reports")

# A crash exits 1 as well, so rc=1 cannot be read as "the queue is empty" -- that sends the
# reader off to write a spec while the manifest was unreadable.
crashing = dict(ghost, name="queue", owner="scripts/af_morning.py",
                argv=[sys.executable, "-c", "1/0"], rc_ok=(0, 1), red_on={1: "empty queue"})
r = af_morning.run(crashing, ROOT)
check(r["verdict"] == af_morning.BLOCKED and "crashed" in r["evidence"],
      f"a traceback at rc=1 is BLOCKED, not 'empty queue' ({r['evidence'][:40]})")

# The summary must say which tasks this repo cannot run, or three green rows read as "all done".
double = af_morning.summary(
    [{"task": "audit", "verdict": "BLOCKED", "evidence": "no token"},
     {"task": "queue", "verdict": "RED", "evidence": "no spec"}], _at(7, 0))
check("BLOCKED+RED" in double, "a blocked and a red are both named, not one hiding the other")
check("not run from this repo" in double and "af_trade_heartbeat.py" in double
      and "af_revenue_verify.py" in double, "the summary maps the tasks it does not run")
check(sum(1 for n, _o, _w in af_morning.NOT_HERE if n) == 8,
      "eight tasks of AF_MORNING_PROMPT.md are mapped as not run here")

# Four fires must not post the same report four times.
a = af_morning.summary([{"task": "queue", "verdict": "GREEN", "evidence": "spec"}], _at(7, 0))
b = af_morning.summary([{"task": "queue", "verdict": "GREEN", "evidence": "spec"}], _at(9, 30))
c = af_morning.summary([{"task": "queue", "verdict": "RED", "evidence": "no spec"}], _at(9, 30))
check(af_morning.same_report(a, b), "the same report under a new stamp is not a new comment")
check(not af_morning.same_report(a, c), "a changed verdict is a new comment")

# Every task the prompt table lists is either executed here or mapped as not-run-here.
doc_rows = re.findall(r"^\| \d+ \| ([^|]+?) \|", doc, re.M)
executed = {t["name"] for t in af_morning.TASKS} | {n for n, _o, _w in af_morning.NOT_HERE}
accounted = executed | {"covers / shelves", "cash lane", "trade lane", "brain half",
                        "queue (content)", "covers", "shelves"}
missing = [r.strip() for r in doc_rows if r.strip() not in accounted]
check(not missing, f"every task in the prompt table has a home ({missing})")


# The dispatch line used to say "N dispatched or flagged", which was true in neither mode: in
# report-only nothing is dispatched, and a rail held back by the spin cap was counted as a
# dispatch. Each outcome the dispatcher prints is now counted by name.
stub_out = ("a: DUE -- cron 05:45 passed, no run since\n"
            "b: ok -- ran 10 min ago\n"
            "dispatched one a\n"
            "c: DUE but already woken 3 times in the last hour -- refusing to spin (cap 3)\n")
with tempfile.TemporaryDirectory() as tmp:
    disp = {"name": "dispatch", "owner": "scripts/af_morning.py",
            "argv": [sys.executable, "-c", f"print({stub_out!r})"],
            "report_argv": [sys.executable, "-c", f"print({stub_out!r})"],
            "what": "stub", "rc_ok": (0,)}
    r = af_morning.run(disp, ROOT, dispatch=True)
    check("1 dispatched" in r["evidence"] and "1 held by a guard" in r["evidence"],
          f"the dispatch evidence counts what happened ({r['evidence'][:70]})")
    # In report-only the real dispatcher prints no "dispatched one" line at all: --dispatch is
    # what it is called without, so the stub mirrors that.
    quiet_out = stub_out.replace("dispatched one a\n", "")
    disp["report_argv"] = [sys.executable, "-c", f"print({quiet_out!r})"]
    r = af_morning.run(disp, ROOT, dispatch=False)
    check("0 dispatched" in r["evidence"] and "report only" in r["evidence"],
          f"report-only says it dispatched nothing ({r['evidence'][:70]})")

note_a = af_morning.summary([{"task": "queue", "verdict": "GREEN", "evidence": "s"}], _at(7, 0))
note_b = af_morning.summary([{"task": "queue", "verdict": "GREEN", "evidence": "s"}], _at(12, 0),
                            "report only (12:00 Bangkok is outside 06:30-10:30) -- nothing was dispatched")
check(af_morning.same_report(note_a, note_b),
      "how the fire ran (live vs report-only) does not make it a new report")

print()
if failures:
    print(f"FAILED ({len(failures)} failures)")
    for f in failures:
        print("  -", f)
    raise SystemExit(1)
print("PASS: the 07:00 run calls its owners in order, fails closed, and the prompt still matches")
