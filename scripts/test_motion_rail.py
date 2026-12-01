#!/usr/bin/env python3
"""The motion rail must find the queued stories and read a refusal as a refusal.

The failure this guards against is the quiet one: a driver that treats "spacing
the posts out" as a success would report a publish that never happened, and one
that re-picks a published story would post it twice.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import motion_rail as M  # noqa: E402

CHECKS: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f" -- {detail}" if detail and not ok else ""))


def main() -> int:
    manifest = {"shorts": {"motion-201": {"video_id": "abc"}}}
    due = M.pick_due(["content/motion/202.json", "content/motion/201.json",
                      "content/motion/203.json"], manifest)
    check("a story the manifest holds is skipped",
          [os.path.basename(p) for p in due] == ["202.json", "203.json"], str(due))

    check("the order is stable", M.pick_due(["b.json", "a.json"], {"shorts": {}}) == ["a.json", "b.json"])

    check("a live URL reads as live", M.classify("  live: https://youtu.be/abc\n") == "live")
    check("the 2 h gap reads as a refusal",
          M.classify("only 0.2h since the last post (need 2.0h) -- spacing the posts out") == "refused")
    check("a cap stop reads as a refusal",
          M.classify("3 uploads in the last 24h, the cap is 3 -- refusing") == "refused")
    check("a build error is an error",
          M.classify("RuntimeError: build failed: ffprobe missing") == "error")
    check("a refusal is not read as live by the URL in the story",
          M.classify("story https://example.com\nspacing the posts out") == "refused")

    bad = CHECKS.count(False)
    print(f"\n{len(CHECKS) - bad}/{len(CHECKS)} checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
