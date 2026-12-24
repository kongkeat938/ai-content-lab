#!/usr/bin/env python3
"""The builder must find ffmpeg even when it runs from the scripts directory.

Measured 2026-12-24: `python3 scripts/af_short_build.py` died with
"ModuleNotFoundError: 'progress' is not a package" -- scripts/progress.py shadows the pip
package that static_ffmpeg imports. af_short_cut.py had always sanitised sys.path before that
import; af_short_build.py had not, so the same repo behaved two ways. This drives the resolver
with the scripts directory ON sys.path, which is the state that used to fail.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import af_short_build as b  # noqa: E402

fails = []


def check(ok: bool, what: str, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}{' -- ' + detail if detail else ''}")
    if not ok:
        fails.append(what)


print("builder resolves ffmpeg from anywhere")
check("progress.py" in os.listdir(HERE), "the shadowing scripts/progress.py is still there (the trap)")

if not shutil.which("ffmpeg") and importlib.util.find_spec("static_ffmpeg") is None:
    print("SKIP: neither ffmpeg nor static_ffmpeg is installed here")
    sys.exit(0)

# The relative form is the one that broke in practice: sys.path.insert(0, "scripts") puts a
# path on sys.path that is not the absolute scripts directory, so a plain `x != here` missed it.
sys.path.insert(0, os.path.relpath(HERE, os.getcwd()))
try:
    ff = b.ffmpeg()
    fp = b.ffprobe()
    check(bool(ff) and os.path.exists(ff), "ffmpeg() returns a real binary")
    check(bool(fp) and os.path.exists(fp), "ffprobe() returns a real binary")
except SystemExit as exc:
    check(False, "the resolver did not abort", str(exc))

print()
if fails:
    print(f"FAILED ({len(fails)})")
    sys.exit(1)
print("PASS: the builder finds ffmpeg from the scripts directory (absolute and relative)")
