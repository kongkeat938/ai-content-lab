#!/usr/bin/env python3
"""The night hand-off must survive the build's own dirty ledger and a skipped rebuild.

Measured 2026-12-13: the 90-min build and the Release both succeeded, then the
hand-off died at `git pull --rebase` with "You have unstaged changes" because the
build stamps content/bed_ledger_dharma.json. The finished video stayed on the
Release. This test can fail: remove --autostash and it exits 1.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
text = open(os.path.join(ROOT, ".github/workflows/night-compilation.yml"),
            encoding="utf-8").read()
fails = []
if "git pull --rebase --autostash origin main" not in text:
    fails.append("the hand-off pull must use --autostash (the build leaves a dirty ledger)")
if "git pull --rebase origin main" in text:
    fails.append("a bare pull is still present")
if "work/night/source.jpg" not in text:
    fails.append("the release/recovery must carry the source art for the cover")
if "--pattern video.mp4" not in text:
    fails.append("an old release without source art needs the video-frame fallback")
if fails:
    for f in fails:
        print("FAIL:", f)
    raise SystemExit(1)
print("OK: the night hand-off autostashes, carries source art, and can recover a cover")
