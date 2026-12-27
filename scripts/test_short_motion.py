#!/usr/bin/env python3
"""A Short cut from a still section must be refused, not published.

Measured 2026-12-27: `pcsev-short-af` failed because the reviewer refused
`pcsev_52091438797_s0.mp4` -- "ภาพเป็นภาพนิ่งค้างตลอดทั้งคลิป ไม่มีโมชัน", ACR 2/5.
Measured here on that file: 803 frames, every scene score under 0.0078.

A guard must be able to FAIL: `--selftest` lowers the floor to nothing and expects
a still window to be accepted again.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import af_short_cut as C  # noqa: E402


def build(path: str) -> None:
    """6 s of one frozen colour, then 6 s of a picture that actually travels."""
    subprocess.run(
        [C.exe("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "color=c=0x203040:s=2160x3840:r=30:d=6",
         "-f", "lavfi", "-i", "testsrc=s=4320x7680:r=30:d=6",
         "-filter_complex",
         "[1:v]crop=2160:3840:'(in_w-out_w)*t/6':'0'[m];"
         "[0:v][m]concat=n=2:v=1:a=0[v]",
         "-map", "[v]", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset",
         "ultrafast", path], check=True, stdin=subprocess.DEVNULL)


def main() -> int:
    selftest = "--selftest" in sys.argv
    tmp = tempfile.mkdtemp(prefix="motion_")
    src = os.path.join(tmp, "src.mp4")
    build(src)

    floor = C.MOTION_FLOOR
    if selftest:
        C.MOTION_FLOOR = 0.0     # the pre-fix rule: any window is good enough
    still = C.motion_score(src, 0.0, 3.0)
    moving = C.motion_score(src, 9.0, 3.0)
    print(f"still window {still:.4f}  moving window {moving:.4f} "
          f"(floor {C.MOTION_FLOOR})")

    bad = []
    if still >= C.MOTION_FLOOR:
        bad.append(f"a frozen window scored {still:.4f} and would be cut")
    if moving < C.MOTION_FLOOR:
        bad.append(f"a moving window scored {moving:.4f} and would be refused")
    try:
        at = C.moving_window(src, 0.0, 3.0, tries=4, step=3.0)
    except SystemExit as exc:
        at = None
        bad.append(f"moving_window refused a source that moves: {exc}")
    if at is not None and at < 4.0:
        bad.append(f"moving_window did not slide past the still section (at {at})")
    C.MOTION_FLOOR = floor

    if selftest:
        print("selftest:", "FAILS AS EXPECTED" if bad else "DID NOT FAIL")
        return 0 if bad else 1
    for b in bad:
        print("FAIL:", b)
    print("FAILED" if bad else "PASSED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
