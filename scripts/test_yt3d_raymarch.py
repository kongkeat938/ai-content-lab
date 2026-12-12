"""The 3D picture must exist, be bright enough to pass the audit, and move.

K, 2026-12-11: the channel's picture is a ray-marched 3D tunnel. Three things
have to be true before the rail may claim that:

1. the marcher compiles and writes a valid PPM;
2. the frame is bright enough that `af_media.py audit` does not call it black
   (the floor is mean luminance > 20/255, measured 2026-12-11);
3. two frames a second apart are different — a still frame looped for minutes is
   the "reused content" failure the panel flagged on 2026-11-16.

The test renders at 96x54 so it costs about a second; the same code path at 4K
is what the rail runs.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "yt3d_raymarch.c")


def _ppm_stats(path):
    with open(path, "rb") as f:
        assert f.readline().strip() == b"P6"
        w, h = (int(x) for x in f.readline().split())
        assert int(f.readline()) == 255
        data = f.read()
    assert len(data) == w * h * 3
    return w, h, data


def test_raymarch_renders_bright_moving_frames(tmp: str) -> None:
    binary = os.path.join(tmp, "yt3d")
    subprocess.run(["gcc", "-O2", "-fopenmp", "-o", binary, SRC, "-lm"],
                   check=True, capture_output=True, stdin=subprocess.DEVNULL)
    frames = os.path.join(tmp, "frames")
    os.makedirs(frames)
    subprocess.run([binary, "--out", frames, "--w", "96", "--h", "54",
                    "--fps", "30", "--seconds", "4", "--first", "0", "--count", "31"],
                   check=True, capture_output=True, stdin=subprocess.DEVNULL)

    w, h, first = _ppm_stats(os.path.join(frames, "f00000.ppm"))
    assert (w, h) == (96, 54)
    _, _, later = _ppm_stats(os.path.join(frames, "f00030.ppm"))

    mean = sum(first) / len(first)
    assert mean > 20, f"frame is too dark for the audit floor: mean {mean:.1f}/255"
    assert len(set(first)) > 8, "frame has no tonal range"
    assert first != later, "frames 1s apart are identical - the picture does not move"


def main() -> int:
    """Run the checks without pytest, so `run_tests.py` actually executes them.

    A pytest-only file imported by this suite passes without running anything
    (measured 2026-12-12: the file failed on `import pytest` and, once pytest was
    installed, exited 0 having asserted nothing).
    """
    if shutil.which("gcc") is None:
        print("SKIP: gcc not installed")
        return 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            test_raymarch_renders_bright_moving_frames(tmp)
    except AssertionError as exc:
        print(f"FAIL: {exc}")
        return 1
    print("OK: the ray-marched frame is bright, has tonal range, and moves")
    return 0


if __name__ == "__main__":
    sys.exit(main())
