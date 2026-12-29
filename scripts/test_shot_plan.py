#!/usr/bin/env python3
"""--shot-sec 0 must keep the old output, and --shot-sec 8 must cut.

The motion itself is owned by af_mural_motion.py (test_mural_motion.py renders it). This file guards
the seam: the default build path still emits the pre-2026-12-29 filter, and a non-zero shot length
routes through the module.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_mural_motion as M  # noqa: E402

LEGACY_MARKS = ("crop=w='trunc(iw/{zoom}/2)*2':h='trunc(ih/{zoom}/2)*2'",
                "zoom = f\"(1+0.08*min(t/{share:.3f},1))\"",
                "y='(ih-oh)/2',scale={W}:{H}")


def plan_cases() -> int:
    bad = 0
    shots = M.plan(42.0, max_shot=8.0)
    ok = len(shots) >= 5 and all(s["seconds"] <= 8.0 for s in shots)
    ok = ok and all(a["preset"] != b["preset"] for a, b in zip(shots, shots[1:]))
    print(("ok   " if ok else "FAIL ") + f"42 s at 8 s/shot -> {len(shots)} shots")
    bad += 0 if ok else 1

    ok = M.num_shots(0) == 1 and M.num_shots(22.0) == 4
    print(("ok   " if ok else "FAIL ") + "the planner never returns zero shots")
    bad += 0 if ok else 1

    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "af_longform_build.py"), encoding="utf-8").read()
    ok = all(m in src for m in LEGACY_MARKS)
    print(("ok   " if ok else "FAIL ") + "the frozen legacy filter is still what --shot-sec 0 emits")
    bad += 0 if ok else 1

    ok = "motion.plan(share, max_shot=a.shot_sec)" in src and "motion.filter_for(" in src
    print(("ok   " if ok else "FAIL ") + "a non-zero shot length routes through the module")
    bad += 0 if ok else 1
    return bad


def render_case() -> int:
    if not M.ffmpeg_available():
        print("SKIP no ffmpeg")
        return 0
    d = tempfile.mkdtemp()
    img = os.path.join(d, "i.jpg")
    subprocess.run([M.ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=1920x1080:rate=1:duration=1", "-frames:v", "1", img],
                   check=True, stdin=subprocess.DEVNULL)
    out = os.path.join(d, "o.mp4")
    r = M.render(img, 12.0, out, workdir=os.path.join(d, "t"), out_size=(640, 360))
    ok = 11.7 <= r["duration"] <= 12.3 and len(r["shots"]) == 2
    print(("ok   " if ok else "FAIL ") + f"two shots join to {r['duration']:.2f} s of 12.0")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(1 if (plan_cases() + render_case()) else 0)
