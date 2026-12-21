#!/usr/bin/env python3
"""Guard for watch_hours.py: the ETA math and the counter's invariant must be able to fail."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_hours as W  # noqa: E402

fails = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{' -- ' + detail if detail and not ok else ''}")
    if not ok:
        fails.append(name)


print("watch_hours guard")
check("253 h at 2.39 h/day leaves 1568 days", round(W.eta_days(253.1, 2.39, 4000)) == 1568,
      str(round(W.eta_days(253.1, 2.39, 4000))))
check("a goal already met leaves 0 days", W.eta_days(4100, 2.0, 4000) == 0)
check("a flat channel has no ETA", W.eta_days(100, 0, 4000) is None)
check("a negative rate has no ETA", W.eta_days(100, -1, 4000) is None)

prev = {"ch1": {"hours": 253.1, "subs_gained": 245}}
check("a rising counter passes",
      W.check_monotonic(prev, {"ch1": {"hours": 260.0, "subs_gained": 250}}) == [])
check("a falling hour count FAILS",
      len(W.check_monotonic(prev, {"ch1": {"hours": 200.0, "subs_gained": 245}})) == 1)
check("a falling sub count FAILS",
      len(W.check_monotonic(prev, {"ch1": {"hours": 253.1, "subs_gained": 200}})) == 1)
check("a new channel is not compared",
      W.check_monotonic(prev, {"ch9": {"hours": 1, "subs_gained": 1}}) == [])

rows = [{"channel": "ch1", "hours": 253.1, "hours_per_day": 2.39, "days_to_goal": 1567,
         "subs_gained": 245, "subs_per_day": 1.29, "days_to_subs": 585, "views": 62040,
         "avg_view_s": 36.0, "avg_view_pct": 10.3}]
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as d:
    W.DOC = os.path.join(d, "ANALYTICS.md")
    W.write_doc(rows, "2026-12-21 08:50")
    text = open(W.DOC, encoding="utf-8").read()
check("the doc carries the retention column", "avg view" in text and "36 s (10%)" in text)
check("the doc carries the days-to-goal", "1,567" in text)
print(f"\n{'FAILED' if fails else 'PASSED'} ({len(fails)} failures)")
raise SystemExit(1 if fails else 0)
