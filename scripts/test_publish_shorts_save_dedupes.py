#!/usr/bin/env python3
"""A manifest write may not leave two rows for one upload.

Measured 2026-12-22: the publisher recorded Short 234 at 08:19:55 and
sync_upload_log added `live-uMVFbFdLg2E` for the same upload at 08:20:27, so
content/ch2_shorts.json carried the video twice and test_manifest_ids went red.
Both writers go through save(), so the dedupe lives there.

    python3 scripts/test_publish_shorts_save_dedupes.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publish_shorts as ps

FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + name + (f"\n       {detail}" if not ok else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    d = tempfile.mkdtemp()
    path = os.path.join(d, "m.json")

    man = {"shorts": {"234": {"video_id": "uMVFbFdLg2E"},
                      "live-uMVFbFdLg2E": {"video_id": "uMVFbFdLg2E"}}}
    ps.save(man, path)
    written = json.load(open(path, encoding="utf-8"))
    check("the numbered row wins and the duplicate is dropped",
          list(written["shorts"]) == ["234"], str(list(written["shorts"])))

    man = {"shorts": {"234": {"video_id": "uMVFbFdLg2E"},
                      "235": {"video_id": "aaaaaaaaaaa"}}}
    ps.save(man, path)
    written = json.load(open(path, encoding="utf-8"))
    check("two different uploads are both kept",
          sorted(written["shorts"]) == ["234", "235"], str(sorted(written["shorts"])))

    man = {"videos": [{"video_id": "x"}]}
    ps.save(man, path)
    check("a manifest with no shorts map is written unchanged",
          json.load(open(path, encoding="utf-8")) == man)

    print("\n" + ("FAILED: " + ", ".join(FAILS) if FAILS else "OK test_publish_shorts_save_dedupes"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
