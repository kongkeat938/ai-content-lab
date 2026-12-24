#!/usr/bin/env python3
"""`night_budget.verdict` must refuse the builds that die at the wall.

Measured 2026-12-24: 65 pieces (~91 min of narration) was dispatched with `minutes=0`,
ran 324 min of the 330-min job and was cancelled unfinished. The old guard multiplied
content-minutes by 3.0 and never ran on the nightly path at all, so nothing refused it.
These checks fail if the per-piece cost is dropped, if the 90-min ceiling is lost, or if
a set that measured inside the budget is refused.
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import night_budget as NB  # noqa: E402

failures = 0


def check(ok: bool, what: str) -> None:
    global failures
    print(("ok   " if ok else "FAIL ") + what)
    failures += 0 if ok else 1


def main() -> int:
    # The three builds that bracket the measurement.
    check(NB.verdict(8, 250) is None, "8 pieces / 250 words (11.7 min, 64 min measured) fits")
    check(NB.verdict(20, 578) is None, "20 pieces / 578 words (26.3 min, 162 min measured) fits")

    why = NB.verdict(65, 2007)
    check(why is not None, "65 pieces / 2,007 words (the build cancelled at the wall) is refused")
    check(why is not None and ("ceiling" in why or "runner" in why),
          f"the refusal names its reason ({why})")

    # The budget binds on pieces, so a short set of many pieces is still refused --
    # and for the runner reason, not the ceiling: 400 words is only 18 min.
    why = NB.verdict(40, 400)
    check(why is not None and "runner" in why,
          f"40 tiny pieces are refused on the runner budget ({why})")

    # The 90-min ceiling is independent of the budget: long narration is refused even
    # with few pieces, because the Release cannot carry the file.
    why = NB.verdict(10, 3000)
    check(why is not None and "ceiling" in why, f"136 min of narration is refused ({why})")

    # A real directory read: the count and the words come from the files, not the caller.
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(3):
            open(os.path.join(tmp, f"{i:02d}_x.txt"), "w", encoding="utf-8").write("หนึ่ง สอง สาม")
        pieces, words = NB.measure(tmp)
        check((pieces, words) == (3, 9), f"measure() counts files and words ({pieces}, {words})")

    print(("PASS" if not failures else f"FAIL -- {failures} check(s)") +
          ": the night budget refuses what the runner cannot finish")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
