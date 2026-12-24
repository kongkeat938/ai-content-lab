#!/usr/bin/env python3
"""The fallback builder must open on the episode's own line, not a retired theme."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import spec_open_line as sol  # noqa: E402

fails = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


def main() -> int:
    spec = {"title": "ทำไมสีแดงยังสด", "sections": [
        {"text": "  สีแดงบนผนังอายุสองร้อยปี\nยังสดเพราะอะไร  "},
        {"text": "สอง"},
    ]}
    check(sol.open_line(spec, "hook") == "สีแดงบนผนังอายุสองร้อยปี ยังสดเพราะอะไร",
          "the hook is section 1, whitespace collapsed")
    check(sol.open_line(spec, "subtitle") == "ทำไมสีแดงยังสด", "the subtitle is the spec title")

    long_text = "ก" * 400
    hook = sol.open_line({"sections": [{"text": long_text}]}, "hook")
    check(len(hook) <= sol.HOOK_LIMIT, f"a long section is cut to {len(hook)} chars (<= 261)")
    spaced = sol.open_line({"sections": [{"text": ("word " * 80).strip()}]}, "hook")
    check(len(spaced) <= sol.HOOK_LIMIT and not spaced.endswith("wor"),
          f"a long section is cut on a space boundary ({len(spaced)} chars)")
    check(sol.open_line({"sections": []}, "hook") == "", "a spec with no sections yields nothing")

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "spec.json")
        json.dump(spec, open(path, "w", encoding="utf-8"), ensure_ascii=False)
        out = subprocess.run([sys.executable, os.path.join(HERE, "spec_open_line.py"),
                              "--spec", path, "--field", "hook"],
                             capture_output=True, text=True, check=True,
                             stdin=subprocess.DEVNULL).stdout.strip()
        check(out == "สีแดงบนผนังอายุสองร้อยปี ยังสดเพราะอะไร", f"CLI prints {out!r}")
        missing = subprocess.run([sys.executable, os.path.join(HERE, "spec_open_line.py"),
                                  "--spec", os.path.join(tmp, "nope.json"), "--field", "hook"],
                                 capture_output=True, text=True,
                                 stdin=subprocess.DEVNULL)
        check(missing.returncode == 0 and missing.stdout.strip() == "",
              "a missing spec prints nothing and exits 0 (the caller omits the flag)")

    if fails:
        print(f"FAILED ({len(fails)} failures)")
        return 1
    print("PASS: the opening line comes from the episode's own spec")
    return 0


if __name__ == "__main__":
    sys.exit(main())
