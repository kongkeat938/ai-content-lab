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

print()
if failures:
    print(f"FAILED ({len(failures)} failures)")
    for f in failures:
        print("  -", f)
    raise SystemExit(1)
print("PASS: the 07:00 run calls its owners in order, fails closed, and the prompt still matches")
