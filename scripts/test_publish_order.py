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




# --- cadence: the daily floor and `not_before` ---------------------------------------
def _cadence_bad() -> list[str]:
    """The two ways a publish run gets held, both pure functions, no network."""
    from datetime import datetime, timedelta, timezone
    bad = []
    now = datetime.now(timezone.utc)
    future = (now + timedelta(hours=6)).isoformat()
    past = (now - timedelta(hours=6)).isoformat()
    if not P._due({}):
        bad.append("a row with no not_before must be due")
    if P._due({"not_before": future}):
        bad.append("a row held until +6h must not be due")
    if not P._due({"not_before": past}):
        bad.append("a row whose not_before has passed must be due")
    if not P._due({"not_before": "not-a-date"}):
        bad.append("an unparseable not_before must fail open (due), never wedge the rail")
    naive = (now - timedelta(hours=1)).replace(tzinfo=None).isoformat()
    if not P._due({"not_before": naive}):
        bad.append("a naive timestamp must be read as UTC, not crash")
    if P.over_daily_cap(0, 1):
        bad.append("a fresh day (0 published) must not be capped")
    if not P.over_daily_cap(1, 1):
        bad.append("the floor must bite at exactly max_per_day (1/1)")
    if not P.over_daily_cap(2, 1):
        bad.append("two already published must stay capped (never uncap on a miscount)")
    if P.over_daily_cap(1, 2):
        bad.append("max_per_day=2 must not be capped at 1")
    return bad


def cadence_cases() -> list[str]:
    """`_cadence_bad` plus the proof that it can fail.

    A check whose wrong version still passes is decoration, so the wrong boundary
    (`already > cap`) is installed for one call and must be reported.
    """
    bad = list(_cadence_bad())
    real = P.over_daily_cap
    try:
        P.over_daily_cap = lambda already, cap: already > cap  # the off-by-one
        if not _cadence_bad():
            bad.append("the cap check cannot fail: an off-by-one slipped through")
    finally:
        P.over_daily_cap = real
    for b in bad:
        print("FAIL " + b)
    if not bad:
        print("ok   cadence: not_before fails open and the daily floor bites at the boundary")
    return bad


if __name__ == "__main__":
    sys.exit(main() or (1 if cadence_cases() else 0))
