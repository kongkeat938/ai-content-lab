#!/usr/bin/env python3
"""The 4K bar is measured on the finished file, not trusted from the builder.

K, 2026-11-30: "ภาพและเสียงคุณภาพระดับ 4k ... ต้องใช้ตาดู หูฟัง ตรวจสอบงานทุกงาน".
Before this, every publisher asked the reviewer (eyes and ears) and none asked ffprobe, so a
1080p file carrying a PASS review would have uploaded. This locks the four outcomes:

  3840x2160 + stereo 44.1k  -> allowed
  2160x3840 + stereo 44.1k  -> allowed (a Short)
  1920x1080 + stereo        -> refused, named
  3840x2160 with no audio   -> refused, named

Run: python3 scripts/test_quality_gate.py   (needs ffmpeg/ffprobe)
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import upload_gate as gate  # noqa: E402


def make(path: str, size: str, with_audio: bool) -> None:
    """A real moving picture with a full-band, correctly loud soundtrack.

    A colour card is not a work: since av_audit measures freeze, motion, band edge and
    loudness, a fixture has to be something a viewer would accept or the gate refuses it
    for reasons that have nothing to do with the 4K rule under test.
    """
    w, h = size.split("x")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
           f"testsrc2=size={size}:rate=10:duration=6"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", "anoisesrc=d=6:c=pink:r=48000:a=0.3",
                "-af", "loudnorm=I=-14:TP=-2:LRA=9", "-c:a", "aac", "-ar", "48000", "-ac", "2",
                "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path]
    subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL)


def main() -> int:
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        cases = [
            ("long_4k.mp4", "3840x2160", True, True, "long"),
            ("short_4k.mp4", "2160x3840", True, True, "short"),
            ("hd.mp4", "1920x1080", True, False, None),
            ("silent_4k.mp4", "3840x2160", False, False, None),
        ]
        for name, size, audio, should_pass, kind in cases:
            path = os.path.join(tmp, name)
            make(path, size, audio)
            problems = gate.quality_problems(path, kind)
            if should_pass and problems:
                fails.append(f"{name} was refused but is a 4K work: {problems}")
            elif not should_pass and not problems:
                fails.append(f"{name} passed the 4K gate and should not have")
            elif not should_pass:
                print(f"  ok   {name} refused: {problems[0]}")

        # A PASS review must not launder a file that fails the measured bar.
        hd = os.path.join(tmp, "hd.mp4")
        reviews = os.path.join(tmp, "reviews")
        os.makedirs(reviews, exist_ok=True)
        import json
        from datetime import datetime, timezone
        with open(os.path.join(reviews, gate.md5_of(hd) + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"md5": gate.md5_of(hd), "verdict": "PASS", "refusals": [],
                       "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, fh)
        left = gate.precheck(hd, reviews_dir=reviews)
        if not any("not 4K" in p for p in left):
            fails.append(f"a PASS review let a 1080p file through precheck: {left}")
        else:
            print(f"  ok   a PASS review does not launder a 1080p file: {left[0]}")


        # K: ห้ามซ้ำ. A title that is already live is a repeat, whatever the file is called.
        live = [("เกร็ดความรู้รอบตัว 90 นาที ฟังก่อนนอน", "mVAyEh9p0NA")]
        if not gate.duplicate_problems("เกร็ดความรู้รอบตัว 90 นาที ฟังก่อนนอน", live):
            fails.append("a title that is already live was allowed through")
        else:
            print("  ok   a live title is refused as a duplicate")
        if gate.duplicate_problems("เกร็ดความรู้รอบตัว 120 นาที ฟังก่อนนอน", live):
            fails.append("a different title was called a duplicate")

    for f in fails:
        print("FAIL:", f)
    if fails:
        return 1
    print("OK: 4K picture and sound are measured on the file; a review cannot override them")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
