#!/usr/bin/env python3
"""The Short cutter must take the section it is told to take, and the frame must be vertical.

    python3 scripts/test_af_short_cut.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import af_short_cut  # noqa: E402

RECEIPT = {"video_info": {"chapter_seconds": [22.42, 41.83, 41.78]}}


def check(label: str, cond: bool, detail: str = "") -> None:
    print(("ok   " if cond else "FAIL ") + label + ("" if cond else f"  [{detail}]"))
    if not cond:
        raise SystemExit(1)


def main() -> int:
    start, length = af_short_cut.section_window(RECEIPT, 1, 0.0)
    check("section 1 starts where section 0 ends", abs(start - 22.42) < 1e-6, str(start))
    check("section 1 keeps its own length", abs(length - 41.83) < 1e-6, str(length))
    start, length = af_short_cut.section_window(RECEIPT, 2, 0.5)
    check("pad moves the start back", abs(start - (64.25 - 0.5)) < 1e-6, str(start))
    check("pad adds twice its value", abs(length - 42.78) < 1e-6, str(length))
    try:
        af_short_cut.section_window(RECEIPT, 9, 0.0)
        check("an out-of-range section is refused", False)
    except SystemExit:
        check("an out-of-range section is refused", True)

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "wide.mp4")
        subprocess.run([af_short_cut.exe("ffmpeg"), "-y", "-v", "error", "-f", "lavfi",
                        "-i", "testsrc=size=3840x2160:rate=24:duration=4",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", src],
                       check=True, stdin=subprocess.DEVNULL)
        out = os.path.join(tmp, "short.mp4")
        af_short_cut.cut(src, out, 0.5, 2.0)
        info = af_short_cut.probe(out)
        vs = next(s for s in info["streams"] if s["codec_type"] == "video")
        check("the cut is vertical 4K 2160x3840", (vs["width"], vs["height"]) == (2160, 3840),
              f"{vs['width']}x{vs['height']}")
        check("the cut is as long as asked", abs(float(info["format"]["duration"]) - 2.0) < 0.25,
              info["format"]["duration"])
    print("PASS test_af_short_cut")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
