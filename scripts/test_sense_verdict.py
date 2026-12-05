#!/usr/bin/env python3
"""A frozen picture must be refused, and the rule must not depend on a tuned number.

Calibrated 2026-12-03: a still image scores median 0.00 with every second unchanged, a
slow zoom over the same image scores 1.86 with 2/19 seconds unchanged, and our dharma
long-form scored 0.10 with 179/179 unchanged. The gap is an order of magnitude.
"""
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sense  # noqa: E402
import watch_listen  # noqa: E402

frozen = {"frames": 180, "median_diff": 0.0, "mean_diff": 0.0, "cuts": 0, "still_seconds": 179}
drift = {"frames": 180, "median_diff": 0.10, "mean_diff": 0.11, "cuts": 0, "still_seconds": 179}
zoom = {"frames": 20, "median_diff": 1.86, "mean_diff": 1.61, "cuts": 0, "still_seconds": 2}
quiet = {"silent_pct": 0.0}

cases = [
    (frozen, quiet, "REFUSED", "a picture that never changes"),
    (drift, quiet, "OK", "our own 3.5%/minute drift is movement, not a freeze"),
    (zoom, quiet, "OK", "a visible zoom"),
    (drift, {"silent_pct": 55.0}, "REFUSED", "mostly silent"),
    (zoom, {"silent_pct": 55.0}, "REFUSED", "moving but mostly silent"),
    ({"error": "too few frames decoded"}, quiet, "BLIND", "an unreadable file is not a pass"),
]
bad = 0
for move, air, want, why in cases:
    got, reasons = sense.verdict(move, air)
    if got != want:
        print(f"FAIL: {why} -> {got}, want {want}")
        bad += 1
    if want != "OK" and not reasons:
        print(f"FAIL: {why} must explain itself")
        bad += 1

# The gate that decides an upload (watch_listen) must use this same floor, not the 0.5
# report label: measured 2026-12-05, the label refused every drift-built long-form.
for move, want_frozen, why in ((frozen, True, "a true freeze"),
                               (drift, False, "our own drift"),
                               (zoom, False, "a visible zoom")):
    got = sense.freeze_reason(move)
    if bool(got) != want_frozen:
        print(f"FAIL: freeze_reason on {why} -> {got!r}, want frozen={want_frozen}")
        bad += 1

if "MOVING_MEDIAN" in inspect.getsource(watch_listen):
    print("FAIL: watch_listen gates on sense.MOVING_MEDIAN; it must call sense.freeze_reason")
    bad += 1

if bad:
    sys.exit(1)
print(f"OK: {len(cases)} sense cases; a true freeze is refused, a drift is not")
