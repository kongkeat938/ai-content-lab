#!/usr/bin/env python3
"""`encode_budget.plan` must never choose an encode whose file the Release refuses.

Measured 2026-12-24: a 26.3-minute night build at CRF 20 came out 1.75 GB, i.e.
8.9 Mbps. The same CRF over 90 minutes projects ~6 GB against a 1.95 GB asset cap,
and the old ladder had no answer for that -- it walked to CRF 30, printed a
projection over the limit and rendered for four hours into a file the upload
would reject. The ladder now holds the bitrate instead.

These checks fail if that fallback is removed, if the cap is computed from the
wrong duration, or if a target too long for the budget is rendered anyway.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import encode_budget as EB  # noqa: E402

failures = 0


def check(ok: bool, what: str) -> None:
    global failures
    print(("ok   " if ok else "FAIL ") + what)
    failures += 0 if ok else 1


def main() -> int:
    # 1. A short file fits at a low CRF: the ladder stops there and sets no cap.
    crf, cap, projected = EB.plan(lambda c, k: 0.2 * c / 20, 600)
    check(crf == 20 and cap is None, f"a 10-min file keeps CRF 20 with no cap ({crf}, {cap})")

    # 2. Today's 26-min card measured 1.75 GB at CRF 20, under the 1.80 budget:
    #    the ladder must keep CRF 20 rather than flatten a file that already fits.
    crf, cap, projected = EB.plan(lambda c, k: 1.75 if c == 20 else 0.9, 1580)
    check(crf == 20 and cap is None, f"a 26-min card keeps CRF 20 ({crf}, {cap})")

    # 2b. One that overshoots at 20 steps up to the first CRF that fits.
    crf, cap, projected = EB.plan(lambda c, k: 1.95 if c == 20 else 1.4, 1580)
    check(crf == 22 and cap is None, f"an overshooting card steps to CRF 22 ({crf}, {cap})")

    # 3. A 90-min card that never fits on CRF alone is capped at the budget rate.
    def never_fits(crf: int, cap: float | None) -> float:
        return 6.0 if cap is None else EB.SIZE_LIMIT_GB * 0.98

    crf, cap, projected = EB.plan(never_fits, 5400)
    want = EB.SIZE_LIMIT_GB * 1e9 * 8 / 5400 / 1000
    check(cap is not None and abs(cap - want) < 1,
          f"a 90-min card is capped at the budget rate ({cap:.0f} vs {want:.0f} kbps)")
    check(projected <= EB.SIZE_LIMIT_GB, f"the capped projection fits ({projected:.2f} GB)")

    # 4. The cap is what the floor can carry: 90 min must stay above the build floor.
    check(cap is not None and cap >= EB.BUILD_FLOOR_KBPS,
          f"a 90-min cap ({cap:.0f} kbps) still clears the {EB.BUILD_FLOOR_KBPS:.0f} floor")

    # 5. A target even the cap cannot fit is refused before the render, not after.
    try:
        EB.plan(lambda c, k: 9.9, 20000)
    except SystemExit as exc:
        check("over" in str(exc), "an impossible target refuses before the render")
    else:
        check(False, "an impossible target refuses before the render")

    print(("PASS" if not failures else f"FAIL -- {failures} check(s)") +
          ": the encode plan fits the Release at any length the rail allows")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
