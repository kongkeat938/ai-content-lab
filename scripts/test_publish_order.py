#!/usr/bin/env python3
"""A fresh render must be attempted before a review retry.

Measured 2026-12-29: the ch4 manifest held nine renders from before the 2026-12-22 voice
bed, all refused for an 8 kHz audio band ("telephone-band"), and `publish_batch` walked
the todo list in file order -- so a day with two good `ready` rows still opened by
downloading a 1.5 GB file the reviewer had already refused, spending the run's time on a
file only a re-render can fix.

The rule is one line, so the test proves both directions: put the held row first and it
must come out second; put it back and it must lead again.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publish_batch as P  # noqa: E402

held = {"key": "old", "state": "held_unwatched", "video_url": "https://x", "held_attempts": 1}
ready = {"key": "new", "state": "ready", "video_url": "https://y"}
live = {"key": "done", "state": "published", "video_id": "abc"}
blocked = {"key": "vetoed", "state": "blocked", "video_url": "https://z"}


def names(rows):
    return [v["key"] for v in P.upload_order(rows)]


def main() -> int:
    bad = []
    if names([held, ready, live, blocked]) != ["new", "old"]:
        bad.append(f"ready row was not preferred: {names([held, ready, live, blocked])}")
    if names([ready, held]) != ["new", "old"]:
        bad.append(f"file order should still hold among equals: {names([ready, held])}")
    if names([live, blocked]) != []:
        bad.append(f"terminal rows became uploadable: {names([live, blocked])}")
    if bad:
        for b in bad:
            print("FAIL " + b)
        return 1
    print("ok   a ready row is uploaded before a held retry, and terminal rows never are")
    return 0


if __name__ == "__main__":
    sys.exit(main())
