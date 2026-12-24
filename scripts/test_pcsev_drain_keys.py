#!/usr/bin/env python3
"""The drain must find every row a build left ready -- and only those.

A real manifest on a temp file, no mocks: the failure that matters is a row that is
`ready` but carries a `video_id` (already live, must not be re-uploaded), or a row
that is `ready` with no id (must be uploaded). Getting this set wrong either
re-uploads a published video or leaves a finished render stranded.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pcsev_drain_keys as dk  # noqa: E402

MANIFEST = {"channel": "kongkeat-story", "videos": [
    {"key": "published_ok", "state": "published", "video_id": "abc"},
    {"key": "ready_waiting", "state": "ready", "video_id": None},
    {"key": "ready_already_live", "state": "ready", "video_id": "xyz"},
    {"key": "blocked_row", "state": "blocked"},
    {"key": "ready_no_key_field", "state": "ready", "video_id": None},
    "not-a-dict",
]}

fails = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


def main() -> int:
    keys = [e["key"] for e in dk.waiting(MANIFEST)]
    check(keys == ["ready_waiting", "ready_no_key_field"], f"waiting rows are exactly {keys}")
    check(dk.waiting({"entries": MANIFEST["videos"]}) == dk.waiting(MANIFEST),
          "the legacy `entries` key gives the same answer")

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "ch4_publish.json")
        json.dump(MANIFEST, open(path, "w", encoding="utf-8"))
        listed = subprocess.run([sys.executable, os.path.join(HERE, "pcsev_drain_keys.py"),
                                 "--manifest", path, "--list"],
                                capture_output=True, text=True, check=True,
                                stdin=subprocess.DEVNULL).stdout.strip()
        counted = subprocess.run([sys.executable, os.path.join(HERE, "pcsev_drain_keys.py"),
                                  "--manifest", path, "--count"],
                                 capture_output=True, text=True, check=True,
                                stdin=subprocess.DEVNULL).stdout.strip()
        check(listed == "ready_waiting ready_no_key_field", f"--list prints {listed!r}")
        check(counted == "2", f"--count prints {counted!r}")
        check(dk.waiting({"videos": [{"key": "a", "state": "published", "video_id": "v"}]}) == [],
              "an all-published manifest has nothing waiting")

    # A held row is not published. Measured 2026-12-24: three rows moved from `ready` to
    # `held_unwatched` and a drain that counted only ready rows exited green with nothing
    # on the channel.
    held = {"videos": [
        {"key": "live", "state": "published", "video_id": "v1"},
        {"key": "held_by_gate", "state": "held_unwatched", "held_attempts": 1},
        {"key": "retired_row", "state": "blocked", "blocked_reason": "held 2x"},
        {"key": "waiting_row", "state": "ready"},
    ]}
    check([e["key"] for e in dk.unfinished(held)] == ["held_by_gate", "waiting_row"],
          "unfinished = neither published nor terminal (a held row is not live)")
    check(dk.waiting(held) == [held["videos"][3]], "waiting stays ready-only")

    # classify(): red only when something actually failed. Measured 2026-12-24, the drain went
    # red every 3 h because the one-a-day floor held two rows -- a permanent red is how a real
    # quota block hides.
    check(dk.classify([0], 0)[0] == 0, "published with nothing left is green")
    check(dk.classify([0, 0], 0) == (0, "nothing is waiting"), "nothing left is green and says so")
    rc, why = dk.classify([3, 3], 2)
    check(rc == 0 and "waiting for the next window" in why,
          "two floor deferrals with two rows left is green and names the floor")
    rc, why = dk.classify([0], 2)
    check(rc == 1 and "nothing was tried" in why,
          "rows left after a non-deferral attempt that changed nothing is red")
    check(dk.classify([1], 2)[0] == 1, "a failed attempt is red")
    check(dk.classify([3, 1], 2)[0] == 1, "one failure outvotes any number of deferrals")
    check(dk.classify([5], 0)[0] == 1, "an unknown exit code counts as a failure, not a pass")
    # publish_batch exits 4 for a review refusal. The row is recorded held with the reasons; the
    # way forward is a fresh render. Red would hide a real upload failure behind a verdict.
    rc, why = dk.classify([4, 0], 0)
    check(rc == 0 and "review gate" in why,
          f"a refusal is reported green and names the gate -- {why}")
    check(dk.classify([4, 1], 0)[0] == 1, "a real failure still outvotes a refusal")
    check(dk.classify([], 3)[0] == 1, "rows waiting with no attempt at all is red")

    if fails:
        print(f"FAILED ({len(fails)} failures)")
        return 1
    print("PASS: the drain picks up exactly the rows a build left ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
