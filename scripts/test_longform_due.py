#!/usr/bin/env python3
"""The long-form dispatcher must fire on a lost build and stay quiet otherwise.

A guard that only checks "it dispatches when late" proves nothing; the expensive
failure is the other direction -- a rail that dispatches a 5-hour 4K build every
6 h because the window is too tight. Both directions are asserted here, and the
workflow itself is checked for the two properties that keep it safe.

    python3 scripts/test_longform_due.py
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import longform_due as D  # noqa: E402

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def cases() -> list[str]:
    out = []
    due, why = D.should_dispatch(NOW - timedelta(hours=90), NOW, running=False)
    if not due:
        out.append(f"a 90 h gap did not dispatch ({why})")
    due, why = D.should_dispatch(NOW - timedelta(hours=10), NOW, running=False)
    if due:
        out.append(f"a 10 h gap dispatched ({why})")
    # The normal Fri -> Mon weekend is 72 h plus a build that may run to its
    # 330-minute timeout; that must never look late.
    due, why = D.should_dispatch(NOW - timedelta(hours=72 + 5.5), NOW, running=False)
    if due:
        out.append(f"the weekend gap plus a full build dispatched ({why})")
    due, why = D.should_dispatch(NOW - timedelta(hours=200), NOW, running=True)
    if due:
        out.append(f"dispatched while a build was already running ({why})")
    due, why = D.should_dispatch(None, NOW, running=False)
    if not due:
        out.append(f"a rail with no successful build did not dispatch ({why})")
    # The window itself must sit above the real 72 h weekend gap and below a
    # four-day silence; widening it to "never" is the failure this catches.
    if not (72 + 5.5 < D.WINDOW_H <= 96):
        out.append(f"WINDOW_H={D.WINDOW_H} h does not match the Mon/Wed/Fri cadence "
                   f"(must clear 77.5 h and stay <= 96 h)")
    return out


def workflow_problems() -> list[str]:
    path = os.path.join(ROOT, ".github", "workflows", "longform-due.yml")
    if not os.path.exists(path):
        return ["longform-due.yml is gone -- nothing notices a dropped long-form build"]
    src = open(path, encoding="utf-8").read()
    out = []
    if not re.search(r"^\s*- cron:", src, re.M):
        out.append("longform-due has no cron, so it can only be run by hand")
    if "--dispatch" not in src:
        out.append("longform-due never dispatches; it would report and do nothing")
    if "actions: write" not in src:
        out.append("longform-due lacks actions: write, so the dispatch would 403")
    if re.search(r"^\s*push:", src, re.M):
        out.append("longform-due triggers on push; it must run on its own clock")
    return out


def main() -> int:
    bad = cases() + workflow_problems()
    for b in bad:
        print(f"FAIL: {b}")
    if bad:
        return 1
    print("OK: longform-due fires on a lost build, stays quiet on time, and never "
          "stacks a second build")
    return 0


if __name__ == "__main__":
    sys.exit(main())
