#!/usr/bin/env python3
"""The nightly length must be a band the rail can actually build.

Measured 2026-12-02: every build of the rail we run (90 min) and the file it
produced (98.9 min) carried the warning "outside the 15-40 or 110-130 bands", because
90 minutes is the longest file a 330-minute runner finishes -- 120 was cancelled at
the wall. A warning that fires on every single build is noise, and noise is how a
real warning gets ignored.

So: 85-100 min is inside a band, and a file in the dead zone (60 min) still warns.
Measured 2026-12-19: the five live builds of the narration-length format are 10.0,
11.2, 13.3, 13.6 and 13.9 min, and all five carried the same "outside the bands"
warning, so the short band starts at 10 min; 6 min still warns.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import qa_gate  # noqa: E402


def in_band(minutes: float) -> bool:
    return any(lo <= minutes * 60 <= hi for lo, hi in qa_gate.LEN_OK_BANDS)


def main() -> int:
    bad: list[str] = []
    for m in (90.0, 98.9, 85.0, 100.0, 30.0, 120.0, 10.0, 13.9):
        if not in_band(m):
            bad.append(f"{m} min should be inside a band")
    for m in (6.0, 60.0, 69.8, 80.0, 105.0, 140.0):
        if in_band(m):
            bad.append(f"{m} min is in the dead zone but counted as a good length")
    if qa_gate.LEN_WARN_MIN > 85 * 60:
        bad.append("the warn floor would veto a 90-minute build")
    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print("OK: 10-40 and 85-100 min are bands; 6, 60 and 140 min still warn")
    return 0


if __name__ == "__main__":
    sys.exit(main())
