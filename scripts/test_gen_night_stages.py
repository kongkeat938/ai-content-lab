#!/usr/bin/env python3
"""A set must be able to run longer than one pass of the arc, and still close.

Measured 2026-12-24: `--count 8` writes ~250 Thai words, which built an 11.7-minute
file that was mostly music bed (251 words in 703 s is 21 words a minute -- narration
runs 100-150). The audio gate refuses a bed longer than twice the narration, so the
long-form rail could not build the 60-90 minute file the sleep niche watches, and
`ARC[:count]` silently capped every set at ten pieces. This guard fails if a longer
count truncates again, if the set stops ending on the closing angle, or if the arc
repeats an angle back to back.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gen_night_scripts as G  # noqa: E402

CLOSING = G.ARC[-1][0]


def main() -> int:
    bad = []
    for count in (1, 5, len(G.ARC), len(G.ARC) + 1, 25, 40):
        stages = G.stages_for(count)
        names = [n for n, _ in stages]
        if len(stages) != count:
            bad.append(f"count {count} produced {len(stages)} pieces")
        # A set inside one pass ends wherever the arc ends: the prompt makes the last
        # piece of the set the closing one. Past one pass we append the closer ourselves.
        if count > len(G.ARC) and names[-1] != CLOSING:
            bad.append(f"count {count} ends on {names[-1]!r}, not {CLOSING!r}")
        for a, b in zip(names, names[1:]):
            if a == b:
                bad.append(f"count {count} repeats {a!r} back to back")
        if count == 25 and len(set(names)) < 4:
            bad.append("a long set uses fewer than four different angles")
    try:
        G.stages_for(0)
    except ValueError:
        pass
    else:
        bad.append("count 0 did not raise")
    for b in bad:
        print("FAIL:", b)
    print("FAILED" if bad else f"OK: arc cycles past {len(G.ARC)} pieces and closes on {CLOSING}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
