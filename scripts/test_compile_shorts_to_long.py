"""Guard for compile_shorts_to_long.py -- every refusal must actually fire.

The rule K set (2026-12-28) is *no repeated picture*, so the test proves the compiler
refuses: too few Shorts, the same file twice, a reused Short, and builds once when the
library is clean. It runs the real build (ffmpeg), not a stub.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("csl", os.path.join(HERE, "compile_shorts_to_long.py"))
csl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(csl)

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"PASS {name}")
    else:
        print(f"FAIL {name} {detail}")
        FAILS.append(name)


def clip(path, box, seconds=2.0):
    """A distinct picture, not a distinct colour: the dHash reads shape, so a flat
    frame hashes the same whatever its hue."""
    subprocess.run([csl.FFMPEG, "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"color=c=black:s=720x1280:r=30:d={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                    "-vf", f"drawbox=x={box}:y=0:w=240:h=1280:color=white:t=fill",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
                    "-c:a", "aac", "-shortest", path], check=True)


def run(argv):
    old = sys.argv
    sys.argv = ["compile_shorts_to_long.py"] + argv
    try:
        return csl.main()
    finally:
        sys.argv = old


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="csl_test_")
    old_root, old_channels = csl.ROOT, dict(csl.CHANNELS)
    try:
        csl.ROOT = tmp
        csl.CHANNELS = {"genx": ("ch1", "content/ch1_shorts.json")}
        os.makedirs(os.path.join(tmp, "content"))
        os.makedirs(os.path.join(tmp, "shorts"))
        ledger = {"shorts": {str(i): {"video_id": v} for i, v in
                             ((1, "AAA"), (2, "BBB"), (3, "CCC"), (4, "DDD"))}}
        with open(os.path.join(tmp, "content/ch1_shorts.json"), "w") as fh:
            json.dump(ledger, fh)

        clip(os.path.join(tmp, "shorts", "1.mp4"), 0)
        clip(os.path.join(tmp, "shorts", "2.mp4"), 240)

        base = ["--channel", "genx", "--shorts-dir", os.path.join(tmp, "shorts"),
                "--out", os.path.join(tmp, "out.mp4"), "--min-shorts", "3"]

        rc = run(base)
        check("refuses when there are too few Shorts", rc == 1, f"rc={rc}")

        shutil.copy(os.path.join(tmp, "shorts", "1.mp4"), os.path.join(tmp, "shorts", "3.mp4"))
        rc = run(base)
        check("refuses byte-identical segments", rc == 1, f"rc={rc}")
        os.remove(os.path.join(tmp, "shorts", "3.mp4"))

        clip(os.path.join(tmp, "shorts", "3.mp4"), 480)
        rc = run(base)
        check("builds when every picture is distinct", rc == 0 and os.path.exists(os.path.join(tmp, "out.mp4")),
              f"rc={rc}")
        if os.path.exists(os.path.join(tmp, "out.mp4")):
            dur = csl.probe_duration(os.path.join(tmp, "out.mp4"))
            check("output is a long-form length (not a Short)",
                  dur > 2.5 + 3 * 2.0 - 3 * csl.XFADE - 0.3, f"dur={dur}")

        with open(os.path.join(tmp, "content/ch1_compilations.json")) as fh:
            comp = json.load(fh)
        used = comp["compilations"][0]["shorts"]
        check("ledger records the Shorts that were spent", sorted(used) == ["AAA", "BBB", "CCC"], str(used))

        rc = run(base)
        check("refuses a Short that a compilation already used", rc == 1, f"rc={rc}")
    finally:
        csl.ROOT, csl.CHANNELS = old_root, old_channels
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
