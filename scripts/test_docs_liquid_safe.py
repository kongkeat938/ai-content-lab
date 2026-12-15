#!/usr/bin/env python3
"""docs/ is served by GitHub Pages through Jekyll, and Liquid owns `{{ }}`.

Measured 2026-12-15: one line of docs/PROJECT-MAP.md quoted a workflow expression
(`${{ ... }}`) inside prose, and every push failed "Build with Jekyll -- Liquid
syntax error (line 116): Variable '{{' was not properly terminated". The deploy
step never ran, so the public report site silently stopped updating while every
rail stayed green. Pages only builds on push, so nothing told us.

The fix is an entity (`$&#123;&#123;`), which renders as `{{` and never reaches Liquid.
This guard fails on a raw `{{` in any served markdown outside a `{% raw %}` block.
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")

RAW = re.compile(r"\{%\s*raw\s*%\}.*?\{%\s*endraw\s*%\}", re.S)


def offending(text: str) -> list[int]:
    """Line numbers of a raw `{{` that Liquid would try to parse."""
    masked = RAW.sub(lambda m: " " * len(m.group(0)), text)
    return [i for i, line in enumerate(masked.splitlines(), 1)
            if "{{" in line or "{%" in line]


def main() -> int:
    files = sorted(glob.glob(os.path.join(DOCS, "*.md")))
    bad = []
    for path in files:
        with open(path, encoding="utf-8") as fh:
            for ln in offending(fh.read()):
                bad.append(f"{os.path.relpath(path, ROOT)}:{ln}")
    # A guard that can never fail is decoration: prove the detector sees a real one.
    if not offending("ok\ncosts ${{ secrets.X }}\n"):
        bad.append("self-check: the detector missed a raw {{ on line 2")
    if offending("ok\ncosts $&#123;&#123; secrets.X &#125;&#125;\n"):
        bad.append("self-check: an escaped brace was reported as raw")
    if not files:
        bad.append("no docs/*.md found -- the guard measured nothing (BLIND)")

    for b in bad:
        print("FAIL", b)
    print(f"OK test_docs_liquid_safe ({len(files)} docs files)"
          if not bad else "FAILED test_docs_liquid_safe")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
