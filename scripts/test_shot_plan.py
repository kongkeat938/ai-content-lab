#!/usr/bin/env python3
"""More cuts, not a bigger zoom: prove the shot plan and render two shots for real.

Measured 2026-12-29: one image per section held the frame for 19-42 s with an 8 % push, which a
viewer reads as a slide deck (median long-form AVD 71.5 s, median keep_2min 0 %). The plan below
alternates a wide push with a detail crop so the geometry changes every few seconds; the smoke
test renders one wide and one detail shot with the same filter strings the build uses, so a broken
filter fails here in seconds instead of after a 45-minute render.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_longform_build as B  # noqa: E402

FFMPEG = next((p for p in ("ffmpeg", "/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffmpeg")
               if subprocess.run(["bash", "-lc", f"command -v {p} >/dev/null 2>&1 || test -x {p}"],
                                 capture_output=True).returncode == 0), "")


def plan_cases() -> int:
    bad = 0
    p = B.shot_plan(42.0, 8.0)
    ok = len(p) >= 4 and abs(sum(t1 - t0 for _, t0, t1, _, _ in p) - 42.0) < 0.01
    kinds = [k for k, *_ in p]
    ok = ok and "wide" in kinds and "detail" in kinds and kinds[0] == "wide"
    print(("ok   " if ok else "FAIL ") + f"42 s at 8 s/shot -> {len(p)} shots, kinds={kinds}")
    bad += 0 if ok else 1

    p = B.shot_plan(42.0, 0)
    ok = len(p) == 1 and p[0][1] == 0.0 and p[0][2] == 42.0
    print(("ok   " if ok else "FAIL ") + "shot_sec=0 keeps the legacy one-shot behaviour")
    bad += 0 if ok else 1

    p = B.shot_plan(9.0, 8.0)
    ok = len(p) == 1
    print(("ok   " if ok else "FAIL ") + "a short section is not cut into slivers")
    bad += 0 if ok else 1

    ok = all(0.0 <= x <= 0.25 and 0.0 <= y <= 0.25 for k, _, _, x, y in B.shot_plan(60.0, 7.0) if k == "detail")
    print(("ok   " if ok else "FAIL ") + "detail crops stay inside the frame")
    bad += 0 if ok else 1
    return bad


def render_case() -> int:
    if not FFMPEG:
        print("SKIP no ffmpeg on this box")
        return 0
    d = tempfile.mkdtemp()
    src = os.path.join(d, "src.mp4")
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=1920x1080:rate=30:duration=6", "-pix_fmt", "yuv420p", src],
                   check=True, stdin=subprocess.DEVNULL)
    segs = []
    for i, (kind, t0, t1, x, y) in enumerate([("wide", 0, 3, 0, 0), ("detail", 3, 6, 0.02, 0.04)]):
        out = os.path.join(d, f"s{i}.mp4")
        vf = B.shot_filter(kind, 3.0, x, y, 640, 360)
        subprocess.run([FFMPEG, "-y", "-v", "error", "-ss", str(t0), "-t", str(t1 - t0), "-i", src,
                        "-vf", vf + ",fps=30,format=yuv420p", "-c:v", "libx264", "-preset",
                        "veryfast", "-crf", "28", out], check=True, stdin=subprocess.DEVNULL)
        segs.append(out)
    lst = os.path.join(d, "cat.txt")
    open(lst, "w").write("".join(f"file '{s}'\n" for s in segs))
    joined = os.path.join(d, "joined.mp4")
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", joined], check=True, stdin=subprocess.DEVNULL)
    probe = next((p for p in ("ffprobe", "/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffprobe")), "")
    dur = float(subprocess.run([probe, "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", joined], capture_output=True, text=True).stdout)
    ok = 5.5 <= dur <= 6.5
    print(("ok   " if ok else "FAIL ") + f"wide+detail shots render and join: {dur:.2f} s")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(1 if (plan_cases() + render_case()) else 0)
