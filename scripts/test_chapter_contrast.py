#!/usr/bin/env python3
"""Guards the two measured 2026-12-13 picture failures.

1. The 90-min night file measured contrast 18 (p5..p95); av_quality refuses below
   40. make_chapter_video must apply the measured card grade, not leave it dark.
2. watch_listen's preview took the first 12 s only, so the reviewer called a
   93-min multi-card file "still" after seeing one card. It must sample the whole
   duration.
"""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
chap = open(os.path.join(ROOT, "scripts/make_chapter_video.py"), encoding="utf-8").read()
watch = open(os.path.join(ROOT, "scripts/watch_listen.py"), encoding="utf-8").read()
fails = []
import re
grade = re.search(r"CARD_GRADE = \((.*?)\)", chap, re.S)
if "CARD_GRADE" not in chap or not grade:
    fails.append("make_chapter_video has no measured contrast grade")
else:
    body = grade.group(1)
    gamma = re.search(r"gamma=([0-9.]+)", body)
    if not gamma or float(gamma.group(1)) > 1.20:
        # Measured 2026-12-14: gamma=1.5 turned a graded sky into visible steps and the
        # review gate refused the build ("flat steps over 87% of the sky").
        fails.append("the card grade stretches gamma past the measured 1.20")
    for need, why in (("gradfun", "debands the flat sky"),
                      ("noise=", "keeps a still card changing frame to frame")):
        if need not in body:
            fails.append(f"the card grade does not {why} ({need})")
# A 25% push spread over a 150 s card moves 0.17% a second and reads as a still -- the
# review gate refused the shipped 58-minute file for exactly that (2026-12-14). What
# matters is the zoom change per second, so this checks the rate, not the idiom that
# happened to produce it. 0.5%/s is the floor; card_motion measures 1.17%/s.
rng = re.search(r"MOTION_RANGE\s*=\s*([0-9.]+)", chap)
cyc = re.search(r"MOTION_CYCLE\s*=\s*([0-9.]+)", chap)
if not rng or not cyc or float(cyc.group(1)) <= 0:
    fails.append("the card motion has no measured range/cycle, so its speed is unknown")
elif float(rng.group(1)) / float(cyc.group(1)) < 0.005:
    fails.append("the card moves under 0.5% a second, which reads as a still picture")
zoom_chain = chap.split("zooms.append", 1)[-1].split("\n", 1)[0]
if "card_motion(" not in zoom_chain:
    fails.append("the cards are built without card_motion()")
# The grade must be applied, but exactly once: on the still. Measured 2026-12-14,
# grading every frame encodes at 0.31x realtime against 0.59x for the same picture
# graded once, and that 1.9x is what pushed the 90-min builds past the 330-min wall.
if "CARD_GRADE" in zoom_chain:
    fails.append("the grade runs on every frame (0.31x realtime); bake it into the "
                 "still with grade_still() (0.59x, same picture)")
if not re.search(r"cards\.append\(graded\(", chap) or "def grade_still(" not in chap:
    fails.append("the cards are never graded, so the picture is back to contrast 18")
# The reviewer must be shown the whole file. Checking for the old sampling idiom was
# wrong twice over: it fired on `fps=12` (the preview's frame rate, not a 12 s cut)
# after the preview was rewritten to four 3 s clips spread across the file. So this
# builds a file that is still for 30 s and moves only at the end, and measures what
# the preview actually contains.
import subprocess
import sys
import tempfile
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import sense  # noqa: E402
import watch_listen  # noqa: E402
with tempfile.TemporaryDirectory() as td:
    src = os.path.join(td, "still_then_move.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "color=c=0x203040:s=640x360:d=30",
         "-f", "lavfi", "-i", "testsrc=s=640x360:d=10",
         "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,fps=12",
         "-pix_fmt", "yuv420p", src], check=True, stdin=subprocess.DEVNULL)
    prev = watch_listen.make_preview(src, 40.0, os.path.join(td, "preview.mp4"))
    moved = sense.movement(prev, 12)["mean_diff"]
if moved < 1.0:
    fails.append(f"the reviewer preview misses the moving tail (mean_diff {moved:.2f}): "
                 f"a 93-min file would be judged on one still card again")
if fails:
    for f in fails:
        print("FAIL:", f)
    raise SystemExit(1)
print("OK: cards are graded and the reviewer preview samples the whole clip")
