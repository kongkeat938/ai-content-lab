#!/usr/bin/env python3
"""A terminal entry must never be retried.

Measured 2026-12-03: one "abandoned" entry with a dead release URL failed publish-batch
every three hours for a day, and each failure hid the rest of the batch. This test pins
the rule that stops it, and it can fail: make _publishable ignore the state and it
exits 1.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publish_batch  # noqa: E402

cases = [
    ({"key": "ready-one", "state": "ready"}, True, "a ready entry is publishable"),
    ({"key": "no-state"}, True, "a missing state is publishable"),
    ({"key": "ab", "state": "abandoned"}, False, "an abandoned entry is not retried"),
    ({"key": "ms", "state": "missing_source"}, False, "a missing source is not retried"),
    ({"key": "bl", "state": "blocked"}, False, "a blocked entry is not retried"),
    ({"key": "rt", "state": "retired"}, False, "a retired entry is not retried"),
    ({"key": "sup", "state": "superseded"}, False,
     "a superseded entry (its rebuild is live) is not retried"),
    ({"key": "live", "state": "ready", "video_id": "abc"}, False, "a published entry is not re-uploaded"),
    ({"key": "later", "state": "ready", "not_before": "2999-01-01T00:00:00Z"}, False,
     "an entry held for cadence is not uploaded yet"),
    ({"key": "held-once", "state": "held_unwatched", "held_attempts": 1}, True,
     "a freshly held entry gets one retry in case its file was rebuilt"),
    ({"key": "held-twice", "state": "held_unwatched", "held_attempts": 2}, False,
     "a held entry that already used its retries waits for its producer"),
]
bad = 0
for entry, want, why in cases:
    got = publish_batch._publishable(entry)
    if got != want:
        print(f"FAIL: {why} — got {got}, want {want} ({entry})")
        bad += 1
if bad:
    sys.exit(1)
print(f"OK: {len(cases)} selection cases, terminal entries are never retried")
