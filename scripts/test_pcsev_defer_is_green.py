#!/usr/bin/env python3
"""A healthy deferral must be a green step, and the shell must never read an unset variable.

Measured twice, one day apart:
  * 2026-12-27 (run 52091438797): 948 s render, grade A, release uploaded, **red** because the
    day's cadence was already used -- publish_batch rc=3 was treated as a failure.
  * 2026-12-28 (run 52234564780): the rc=3 branch was fixed but left `msg` unset, and `bash -u`
    turned "ready, deferred" into `msg: unbound variable` -- red again, for the same non-event.

So this test pins the shape of that step, not just its meaning: rc=3 must not exit non-zero, and
every variable the commit line reads must be assigned before the branches.
"""
from __future__ import annotations

import re
from pathlib import Path

WF = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "pcsev-af.yml"
text = WF.read_text(encoding="utf-8")
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


# Slice the whole block from the publish call to the step's exit, so an assignment made before
# the branches counts -- that is exactly the defect: `msg` was set in three branches and read in
# a fourth path.
start = text.index("python3 scripts/publish_batch.py --manifest content/ch4_publish.json")
step = text[start:]
end = step.index("exit $rc")
step = step[:end]

check('msg=""' in step, "msg is initialised before the branches (bash -u cannot bite)")
check(re.search(r'\$rc" -eq 3 \]; then', step) is not None, "the deferral branch is keyed on rc=3")
defer = step[step.index('if [ "$rc" -eq 3 ]'):]
defer = defer[:defer.index("elif")]
check('rc=0' in defer, "rc=3 sets rc=0 -- a deferral is not a failure")
check('msg=' in defer, "the deferral branch assigns msg, so the commit line has a message")
check('[ -n "$msg" ]' in step, "the commit only runs with a message")
check('exit $rc' in text[start:start + end + 40], "the step still exits with publish_batch's own code")

print()
if failures:
    print(f"FAILED ({len(failures)})")
    for f in failures:
        print("  -", f)
    raise SystemExit(1)
print("PASS: a deferred publish is green, and no branch reads an unset variable")
