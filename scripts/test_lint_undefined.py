#!/usr/bin/env python3
"""No script may name a variable that does not exist.

Measured 2026-12-24 twice in one hour: a refactor in af_upload.py removed `got` but left it in
the upload path (run 51610518129: the clip passed the gate, then NameError, nothing uploaded),
and the sweep found two older ones -- `HERE` in publish_youtube.py and `answers` in
video_review.py, left behind when the advisor panel was removed. Unit tests cannot see this:
they call the function you extracted, not the path you broke.

    python3 scripts/test_lint_undefined.py          # all of scripts/*.py
    python3 scripts/test_lint_undefined.py --install  # pip install pyflakes first

Only "undefined name" and syntax errors fail the run. Unused imports are style, not a bug.
"""
from __future__ import annotations

import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv: list[str]) -> int:
    if "--install" in argv:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "pyflakes"],
                       check=False, stdin=subprocess.DEVNULL)
    try:
        import pyflakes  # noqa: F401
    except ImportError:
        # A check that cannot run must say so (AGENTS.md), and it is SKIP not PASS.
        print("SKIP: pyflakes is not installed -- run with --install in the rail")
        return 0

    paths = sorted(glob.glob(os.path.join(HERE, "*.py")))
    r = subprocess.run([sys.executable, "-m", "pyflakes", *paths], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True)
    bad = []
    for line in (r.stdout + r.stderr).splitlines():
        if re.search(r"undefined name|invalid syntax|unexpected", line):
            bad.append(line)
        elif ": " in line and " imported but unused" not in line and " is assigned to but never used" not in line \
                and "redefinition of unused" not in line and "f-string is missing" not in line:
            continue
    for b in bad:
        print("FAIL " + b)
    if bad:
        print(f"FAILED ({len(bad)}): a name that does not exist is a crash, not a style issue")
        return 1
    print(f"PASS: {len(paths)} scripts, no undefined names")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
