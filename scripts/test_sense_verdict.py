#!/usr/bin/env python3
"""A frozen picture must be refused, and the rule must not depend on a tuned number.

Calibrated 2026-12-03: a still image scores median 0.00 with every second unchanged, a
slow zoom over the same image scores 1.86 with 2/19 seconds unchanged, and our dharma
long-form scored 0.10 with 179/179 unchanged. The gap is an order of magnitude.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sense  # noqa: E402

still = {"frames": 180, "median_diff": 0.1, "mean_diff": 0.11, "cuts": 0, "still_seconds": 179}
zoom = {"frames": 20, "median_diff": 1.86, "mean_diff": 1.61, "cuts": 0, "still_seconds": 2}
quiet = {"silent_pct": 0.0}

cases = [
    (still, quiet, "REFUSED", "a long-form that never moves"),
    (zoom, quiet, "OK", "a slow zoom is enough"),
    (still, {"silent_pct": 55.0}, "REFUSED", "mostly silent"),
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
if bad:
    sys.exit(1)
print(f"OK: {len(cases)} sense cases; a frozen picture is refused, an unreadable file is BLIND")
