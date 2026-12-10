"""Measure how smooth a camera move is.

A slow push that jumps between whole pixels looks shaky even when the file is
fine. The tell is the step size: a smooth move changes by nearly the same amount
every frame, a shaky one alternates large and zero. So we take consecutive
frames, measure the mean absolute difference, and report the spread of those
steps. Lower spread = smoother.

    python3 scripts/measure_motion.py out/a.mp4 out/b.mp4
"""
from __future__ import annotations

import os
import shutil
import statistics
import subprocess
import sys
import tempfile

try:
    import static_ffmpeg

    static_ffmpeg.add_paths()
    _STATIC = os.path.dirname(static_ffmpeg.__file__)
except Exception:
    _STATIC = ""

from PIL import Image, ImageChops, ImageStat

FF = shutil.which("ffmpeg") or (os.path.join(_STATIC, "bin", "linux", "ffmpeg") if _STATIC else "ffmpeg")


def frames(path: str, tmp: str, n: int = 40) -> list:
    out = os.path.join(tmp, "f%03d.png")
    subprocess.run([FF, "-y", "-v", "error", "-i", path, "-vf", "scale=540:-2",
                    "-frames:v", str(n), out], check=True, stdin=subprocess.DEVNULL)
    import glob

    return sorted(glob.glob(os.path.join(tmp, "f*.png")))


def smoothness(path: str) -> tuple:
    tmp = tempfile.mkdtemp()
    fs = frames(path, tmp)
    prev, steps = None, []
    for p in fs:
        im = Image.open(p).convert("L")
        if prev is not None:
            steps.append(ImageStat.Stat(ImageChops.difference(prev, im)).mean[0])
        prev = im
    shutil.rmtree(tmp, ignore_errors=True)
    if len(steps) < 3:
        return 0.0, 0.0
    return statistics.fmean(steps), statistics.pstdev(steps)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    for path in sys.argv[1:]:
        mean, spread = smoothness(path)
        ratio = spread / mean if mean else 0
        print(f"{os.path.basename(path):28} mean step {mean:5.2f}  spread {spread:5.2f}  "
              f"shakiness {ratio:4.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
