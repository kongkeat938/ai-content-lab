#!/usr/bin/env python3
"""An alert title must not change when only the measurement changes.

Measured 2026-12-27/28: three open issues for one condition -- #518 (-10.1%), #520 (-1x%), #521
(-10.6%). The dedupe in brain_wake searches open issues by title, and the title was the fault text
with the percentage in it, so every run created a new "fault" and none of them could see the
others. The numbers belong in the body.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain_wake  # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


real = [
    "long-form watch-hours are falling: 66.9 h in the last 28 days vs a median 74.4 h over the "
    "previous 12 samples (-10.1%) -- reach, not supply, is the constraint",
    "long-form watch-hours are falling: 66.4 h in the last 28 days vs a median 74.3 h over the "
    "previous 13 samples (-10.6%) -- reach, not supply, is the constraint",
]
titles = {brain_wake.alert_title(f) for f in real}
check(len(titles) == 1, f"the same condition at two measurements is one title ({titles})")
check(all(not any(c.isdigit() for c in t) for t in titles), "the title carries no digits")
check(titles == {"brain-wake: long-form watch-hours falling"}, f"the title names the kind ({titles})")

stale = brain_wake.alert_title("the YPP counter is stale: last sample 41.2 h old (2026-12-26T12:00)")
blind = brain_wake.alert_title("the YPP counter is BLIND: cannot read docs/watch_hours.json (OSError)")
check(stale != blind, "two different kinds get two different titles")
check(not any(c.isdigit() for c in stale + blind), "no digits in the derived titles either")

unknown = brain_wake.alert_title("weird new fault 42 of 7 things")
check(not any(c.isdigit() for c in unknown) and unknown.startswith("brain-wake: "),
      f"an unknown fault still yields a numberless title ({unknown!r})")

prompt = brain_wake.build_prompt({"rails_asleep": [], "rails_failing": [], "orphaned_clips": [],
                                  "heartbeat_error": None,
                                  "business": {"falling": True, "longform_hours": 66.9,
                                               "baseline_hours": 74.4, "change_pct": -10.6,
                                               "measured_at": "2026-12-28T00:00", "sample_age_h": 1.0}})
check("brain-wake: long-form watch-hours falling" in prompt,
      "the wake prompt hands the agent the exact numberless title to use")
check("comment there instead of opening a second one" in prompt, "the prompt asks for one issue, not one per run")

print()
if failures:
    print(f"FAILED ({len(failures)})")
    for f in failures:
        print("  -", f)
    raise SystemExit(1)
print("PASS: one condition -> one title -> one issue; the numbers stay in the body")
