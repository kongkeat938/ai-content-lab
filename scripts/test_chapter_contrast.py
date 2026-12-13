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
if "CARD_GRADE" not in chap or "eq=gamma=1.5:contrast=1.3:brightness=0.04" not in chap:
    fails.append("make_chapter_video has no measured contrast grade")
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
