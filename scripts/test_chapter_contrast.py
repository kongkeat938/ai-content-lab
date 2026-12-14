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
if "min(on," not in chap:
    # A 25% push spread over a 150 s card moves 0.17% a second and reads as a still.
    fails.append("the card motion never finishes its push, so the card reads as still")
if "CARD_GRADE" not in chap.split("zooms.append", 1)[-1]:
    fails.append("the card motion chain does not apply CARD_GRADE")
if "fps=12" in watch:
    fails.append("watch_listen still cuts the preview from the first 12 s")
if "fps = 12.0 / max(duration, 1.0)" not in watch:
    fails.append("watch_listen does not sample across the whole duration")
if fails:
    for f in fails:
        print("FAIL:", f)
    raise SystemExit(1)
print("OK: cards are graded and the reviewer preview samples the whole clip")
