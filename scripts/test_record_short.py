#!/usr/bin/env python3
"""record_short must never file an id that another manifest already counts.

Measured 2026-12-12: a hand-uploaded Short was recorded into ch1_shorts.json while
ch1_publish.json already carried it, and test_manifest_ids refused the tree.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import record_short  # noqa: E402


def main() -> int:
    fails = []
    found = record_short.find_elsewhere("ch1", "Lqs6pXr7Fxo")
    if found != "ch1_publish.json":
        fails.append(f"a known id was not found in the publish manifest (got {found!r})")
    if record_short.find_elsewhere("ch1", "zzzzzzzzzzz") is not None:
        fails.append("an unknown id was reported as already recorded")
    for f in fails:
        print("FAIL", f)
    print("OK test_record_short" if not fails else "FAILED test_record_short")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
