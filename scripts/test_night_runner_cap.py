#!/usr/bin/env python3
"""The length gate must refuse a build the runner cannot finish -- and prove it.

Measured 2026-12-02: a 120-minute build ran 5 h 30 min and was cancelled at the
job's 330-minute wall, after the earlier gate had approved it from a 2.33
min/content-minute estimate taken only from builds that HAD finished. The build
that dies is the one that sets the floor, not the average of the survivors.

So the gate is re-run here exactly as the workflow runs it, and both directions
are checked: 90 must pass, 120 must be refused.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WF = os.path.join(ROOT, ".github", "workflows", "night-compilation.yml")


def gate() -> tuple[float | None, int | None, int | None]:
    src = open(WF, encoding="utf-8").read()
    def num(pattern, cast):
        m = re.search(pattern, src, re.M)
        return cast(m.group(1)) if m else None
    return (num(r"^\s*RATE=([0-9.]+)", float),
            num(r"^\s*CAP=([0-9]+)", int),
            num(r"inputs\.minutes \|\| '(\d+)'", int))


def allowed(minutes: int, rate: float, cap: int) -> bool:
    return int(minutes * rate) <= cap


def main() -> int:
    rate, cap, default = gate()
    bad = []
    if rate is None or cap is None or default is None:
        print("FAIL: the gate has no RATE/CAP/default to check -- it cannot refuse anything")
        return 1
    if allowed(120, rate, cap):
        bad.append(f"the gate still allows 120 min ({int(120*rate)} <= {cap}) -- that build was "
                   f"cancelled at the wall on 2026-12-02")
    if not allowed(90, rate, cap):
        bad.append(f"the gate refuses 90 min ({int(90*rate)} > {cap}) -- the longest build this rail "
                   f"has actually finished")
    if default > 90:
        bad.append(f"the workflow still defaults to {default} min")
    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print(f"OK: {rate} min of runner per content minute, cap {cap} -> 90 passes "
          f"({int(90*rate)}), 120 refused ({int(120*rate)}), default {default}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
