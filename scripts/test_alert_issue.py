#!/usr/bin/env python3
"""The alert issue must close on recovery, and only its own rail.

Measured 2026-12-14: 30 alert issues were open, the oldest two days old, every cause
already fixed. The failure step created and nothing closed, so "30 open" was noise and
an alert channel that is always red is not an alert. These checks pin the matching
rule that makes closing safe: exact title, so the genx recovery cannot close the
night rail's issue.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alert_issue as ai  # noqa: E402


def main() -> int:
    fails = []
    if not ai.matches("genx-longform run failed", "genx-longform run failed"):
        fails.append("an exact title no longer matches -- nothing would ever close")
    if not ai.matches("  Genx-Longform   RUN failed ", "genx-longform run failed"):
        fails.append("case and spacing drift stops the close -- GitHub edits titles")
    if ai.matches("night-compilation run failed", "genx-longform run failed"):
        fails.append("one rail's recovery would close another rail's issue")
    if ai.matches("genx-longform run failed again", "genx-longform run failed"):
        fails.append("a different issue would be closed by a prefix match")

    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "alert_issue.py"), encoding="utf-8").read()
    if '"state": "closed"' not in src:
        fails.append("the script never closes an issue")
    if "--close" not in src:
        fails.append("there is no close mode to call on success")

    for f in fails:
        print("FAIL:", f)
    if fails:
        return 1
    print("OK: an alert closes on its own recovery and never on another rail's")
    return 0


if __name__ == "__main__":
    sys.exit(main())
