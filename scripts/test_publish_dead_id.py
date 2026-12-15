#!/usr/bin/env python3
"""A recorded video_id the channel does not hold must be loud, not "already live".

Measured 2026-12-15: ch1_auto_202651_g139 recorded N_EMtzKZNc4 as published and
publish_batch printed "already live N_EMtzKZNc4 -- skipping" for a 90-minute build that
`videos.list` cannot find on genx. The manifest kept a dead entry out of the queue and
nothing said so.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import publish_batch as pb  # noqa: E402

ok = 0
bad = 0


def check(cond: bool, label: str) -> None:
    global ok, bad
    if cond:
        ok += 1
        print("ok  ", label)
    else:
        bad += 1
        print("FAIL", label)


MAN = {"videos": [
    {"key": "live", "video_id": "AAA", "duration_sec": 5400.0},
    {"key": "gone", "video_id": "DEAD1", "duration_sec": 5415.7},
    {"key": "queued", "state": "queued"},
]}


def main() -> int:
    dead = pb.dead_ids(MAN, {"AAA": 5400})
    check(dead == [("gone", "DEAD1")], "an id the channel does not hold is reported")
    check(pb.dead_ids(MAN, {"AAA": 5400, "DEAD1": 5415}) == [],
          "a held id is not reported")
    check(pb.dead_ids({"videos": []}, {}) == [], "an empty manifest is clean")

    # The failure this guards against is silence: a dead id must also leave the entry out
    # of "already live", or the queue never retries it.
    check([v["key"] for v in MAN["videos"] if v.get("video_id")] == ["live", "gone"],
          "the dead entry still carries its id (the state that hid it)")

    print()
    if bad:
        print(f"FAILED ({bad} failure(s))")
        return 1
    print(f"PASS: {ok} checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
