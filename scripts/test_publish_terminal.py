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
# A hold must be written down, not just printed. Measured 2026-12-14: g123 was refused
# four times and g125 three times because the hold lived only in the runner's checkout,
# so every run re-downloaded a 1.5 GB file to learn the same thing again.
entry = {"key": "h", "state": "ready"}
if publish_batch.hold_entry(entry, ["banding is visible", "still picture"]) is not True:
    print("FAIL: the first hold is not reported as first"); bad += 1
if entry["state"] != "held_unwatched" or entry.get("held_attempts") != 1:
    print(f"FAIL: a hold is not recorded ({entry})"); bad += 1
if "banding" not in entry.get("held_reason", ""):
    print("FAIL: the hold does not keep the reviewer's reason"); bad += 1
if publish_batch.hold_entry(entry, ["still"]) is not False:
    print("FAIL: the second hold claims to be first"); bad += 1
if entry["held_attempts"] != 2 or publish_batch._publishable(entry):
    print(f"FAIL: a twice-held entry is still publishable ({entry})"); bad += 1
if bad:
    sys.exit(1)
print(f"OK: {len(cases)} selection cases, terminal entries are never retried")

