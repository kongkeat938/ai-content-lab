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

import pytest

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


@pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not installed")
def test_raymarch_renders_bright_moving_frames(tmp_path):
    binary = tmp_path / "yt3d"
    subprocess.run(["gcc", "-O2", "-fopenmp", "-o", str(binary), SRC, "-lm"],
                   check=True, capture_output=True)
    frames = tmp_path / "frames"
    frames.mkdir()
    subprocess.run([str(binary), "--out", str(frames), "--w", "96", "--h", "54",
                    "--fps", "30", "--seconds", "4", "--first", "0", "--count", "31"],
                   check=True, capture_output=True)

    w, h, first = _ppm_stats(frames / "f00000.ppm")
    assert (w, h) == (96, 54)
    _, _, later = _ppm_stats(frames / "f00030.ppm")

    mean = sum(first) / len(first)
    assert mean > 20, f"frame is too dark for the audit floor: mean {mean:.1f}/255"
    assert len(set(first)) > 8, "frame has no tonal range"
    assert first != later, "frames 1s apart are identical — the picture does not move"
