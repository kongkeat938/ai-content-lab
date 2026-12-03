#!/usr/bin/env python3
"""The review must be able to refuse.

A perception layer that always says OK is decoration. These cases pin the refusals to
things that cannot be argued with -- wrong language, no speech, pictures unrelated to the
words, more than one narrator -- and keep the model's opinion (score) in a separate,
weaker bucket so a non-deterministic grader can never become a hard gate by accident.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perceive  # noqa: E402

good = {"language_spoken": "th", "dead_air": "none", "visual_matches_narration": "yes",
        "voices": "one narrator", "score_0_10": 8, "title_promise_kept": "yes"}

cases = [
    (dict(good), "OK"),
    ({**good, "language_spoken": "other"}, "REFUSED"),
    ({**good, "dead_air": "long stretches with no speech"}, "REFUSED"),
    ({**good, "visual_matches_narration": "no"}, "REFUSED"),
    ({**good, "voices": "several"}, "REFUSED"),
    ({**good, "score_0_10": 3}, "FLAGGED"),
    ({**good, "title_promise_kept": "no"}, "FLAGGED"),
]
bad = 0
for report, want in cases:
    got, why = perceive.verdict(report)
    if got != want:
        print(f"FAIL: {report} -> {got}, want {want}")
        bad += 1
    if want != "OK" and not why:
        print(f"FAIL: {want} must carry a reason, got none for {report}")
        bad += 1
if bad:
    sys.exit(1)
print(f"OK: {len(cases)} verdict cases; refusals carry reasons")
