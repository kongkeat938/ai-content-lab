#!/usr/bin/env python3
"""A piece that has drifted off its theme must be rewritten, not shipped.

Measured 2026-12-27: `ch1_auto_202652_g171` was titled "ดึงโทรศัพท์ออกห่างจากตัวคุณ"
and its opening piece said exactly that -- then the fixed sleep ARC took over and
pieces 02..06 became a body-scan (theme fit 15-21%). The reviewer refused it:
"ภาพและข้อความในวิดีโอไม่ตรงกับหัวข้อเรื่องที่กำหนด".

The generator now measures theme fit per piece and retries below the floor.
A guard must be able to FAIL: `--selftest` drops the floor to zero and expects a
drifted piece to be accepted again.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gen_night_scripts as G  # noqa: E402

THEME = "ดึงโทรศัพท์ออกห่างจากตัวคุณ"
BAD = os.path.join(ROOT, "content", "ch1_auto_202652_g171")


def main() -> int:
    selftest = "--selftest" in sys.argv
    floor = 0.0 if selftest else G.THEME_FLOOR
    bad = []
    good = os.path.join(BAD, "01_open.txt")
    drifted = [os.path.join(BAD, n) for n in
               ("02_body.txt", "03_breath.txt", "04_letgo.txt", "06_gratitude.txt")]
    if not os.path.exists(good):
        print("SKIP: the measured set is not in this checkout")
        return 0
    with open(good, encoding="utf-8") as fh:
        if floor and G.theme_fit(THEME, fh.read()) < floor:
            bad.append("the on-theme opening piece was refused")
    for p in drifted:
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fh:
            fit = G.theme_fit(THEME, fh.read())
        if fit >= floor:
            bad.append(f"{os.path.basename(p)}: drifted piece scored {fit:.0%} "
                       f"and would ship (floor {floor:.0%})")
    if G.theme_fit("", "อะไรก็ได้") != 1.0:
        bad.append("an empty theme must not refuse everything")
    if selftest:
        ok = not bad
        print("selftest:", "FAILS AS EXPECTED" if not ok else "DID NOT FAIL")
        return 0 if not ok else 1
    for b in bad:
        print("FAIL:", b)
    print("FAILED" if bad else "PASSED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
