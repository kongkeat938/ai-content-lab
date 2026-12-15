#!/usr/bin/env python3
"""The build must refuse a still card BEFORE the render, not after it.

Measured 2026-12-14: a 58-minute file with a 0.17%/s drift shipped, the review gate
called it "ภาพนิ่งค้างตลอดทั้งคลิป", and five hours of 4K render were already spent.
The build's verify measured loudness, peak, bitrate and size -- never whether the
picture moves -- so nothing in the pipeline could fail on it.

This renders the chain the build uses for 8 s and measures it, twice: once with the
real card motion (must pass the floor) and once with a held still (must fail it), so
the gate is proven to be able to say no.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import generative_art  # noqa: E402
import make_chapter_video as m  # noqa: E402
import make_poster  # noqa: E402

CHECKS: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f" ({detail})" if detail else ""))


def card(tmp: str) -> str:
    """A real card: the generator's art plus the poster's text, graded as the build does.

    A smooth synthetic gradient is not a fair fixture -- it pans to 0.59 where a real
    textured card pans to 9-30, because a gradient barely changes when it slides.
    """
    art = os.path.join(tmp, "art.png")
    generative_art.generate("truchet", 7, m.W, "midnight").save(art)
    poster = os.path.join(tmp, "poster.jpg")
    make_poster.build(art, poster, "คืนนี้หลับให้สบาย", "ปล่อยวาง", 0,
                      chapter="บทที่ 1", index="01", scale=m.CARD_SCALE)
    graded = os.path.join(tmp, "graded.jpg")
    m.grade_still(poster, graded)
    return graded


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        src = card(tmp)
        moved = m.motion_gate(src, m.card_motion(0), tmp)
        check("a real card passes the motion floor", moved >= m.MOTION_FLOOR,
              f"mean_diff {moved:.2f} vs floor {m.MOTION_FLOOR}")

        held = "zoompan=z='1.0':d=1:s=3840x2160"
        still = m.motion_gate(src, held, tmp)
        check("a held still fails the same floor", still < m.MOTION_FLOOR,
              f"mean_diff {still:.2f} vs floor {m.MOTION_FLOOR}")

    chap = open(os.path.join(HERE, "make_chapter_video.py"), encoding="utf-8").read()
    build = chap.split("def build(", 1)[-1]
    check("build() measures the motion before the render",
          "motion_gate(" in build.split("merge_clips(", 1)[0], "not called before merge")
    check("build() refuses a card under the floor",
          "MOTION_FLOOR" in build and "SystemExit" in build, "no refusal on the floor")
    check("the receipt carries the measured number",
          "motion_mean_diff" in build, "the review issue cannot show it")

    bad = CHECKS.count(False)
    print(f"\n{len(CHECKS) - bad}/{len(CHECKS)} checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
