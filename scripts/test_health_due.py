#!/usr/bin/env python3
"""A terminal long-form entry is not "due", even when it has no video_id.

Measured 2026-12-13: night_auto_202647_r22 was abandoned after its rebuilt twin
(_r2) went live, but health.py counted every entry without a video_id as due.
The health report therefore asked for a 120-minute rebuild that was already done.
This test can fail: make long_due ignore the state and it exits 1.
"""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import health  # noqa: E402

now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
cases = [
    ({"key": "fresh"}, True, "an entry with no state and no video_id is due"),
    ({"key": "ab", "state": "abandoned"}, False, "abandoned is terminal"),
    ({"key": "sup", "state": "superseded"}, False, "superseded is terminal"),
    ({"key": "ret", "state": "retired"}, False, "retired is terminal"),
    ({"key": "blk", "state": "blocked"}, False, "blocked is terminal"),
    ({"key": "live", "video_id": "abc"}, False, "a live video is not due"),
    ({"key": "held", "not_before": (now + timedelta(days=1)).isoformat()}, False,
     "a held entry is not due yet"),
    ({"key": "past", "not_before": (now - timedelta(days=1)).isoformat()}, True,
     "a past not_before is due"),
]
bad = 0
for entry, want, why in cases:
    got = health.long_due(entry, now)
    if got != want:
        print(f"FAIL: {why} — got {got}, want {want} ({entry})")
        bad += 1
if bad:
    sys.exit(1)
print(f"OK: {len(cases)} due cases, terminal entries are not due")
