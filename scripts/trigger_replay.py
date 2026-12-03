#!/usr/bin/env python3
"""Replay the incidents that actually happened against the triggers we would install.

A trigger is only worth installing if it fires on something that already went wrong. This
takes docs/incidents.jsonl -- ten real failures from 2026-12-02 and 12-03 -- and asks, for
each one, which trigger would have woken the agent, how long until it knew, and whether
that trigger exists today.

A coverage entry that names a script must name one that exists, so the table cannot claim
a mechanism we never built.

    python3 scripts/trigger_replay.py
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# incident -> (trigger, mechanism, minutes until the agent would know)
COVERAGE = {
    "INC-001": ("duration mismatch", "scripts/verify_night.py", 30),
    "INC-002": ("a rail crashes twice", "scripts/heartbeat.py", 120),
    "INC-003": ("silence while the day is running", "scripts/heartbeat.py", 90),
    # No mechanism exists for these two yet: nothing fails, so nothing fires. They are
    # the reason this table exists -- a trigger list that covers everything is a fiction.
    "INC-004": ("a ready entry with no publisher", None, None),
    "INC-005": ("green build, no video", None, None),
    "INC-006": ("a clip shorter than its label", "scripts/yt_duration.py", 1440),
    "INC-007": ("a guard that cannot fail", "scripts/test_rail_chain.py", 0),
    "INC-008": ("one video id under two keys", "scripts/check_duplicates.py", 0),
    "INC-009": ("a counter that disagrees with analytics", "scripts/counter_ledger.py", 1440),
    "INC-010": ("a source that answers 404", "scripts/publish_batch.py", 180),
}

# The silence trigger deserves its own line: heartbeat's 26 h window is three times too
# slow for a channel that publishes daily. INC-003 was eight silent hours, and it stayed
# invisible until a human looked.
SILENCE_WINDOW_MINUTES = 26 * 60
INCIDENT_003_SILENCE_MINUTES = 8 * 60


def main() -> int:
    path = os.path.join(ROOT, "docs", "incidents.jsonl")
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    caught, missing, blind = [], [], []
    print(f"{'id':9} {'trigger':38} {'know in':>9}  mechanism")
    for r in rows:
        iid = r.get("id")
        trigger, mech, minutes = COVERAGE.get(iid, (None, None, None))
        if mech is None:
            blind.append(iid)
            print(f"{iid:9} {'-- nothing fires today --':38} {'':>9}  "
                  f"{trigger or ''}: {r.get('title','')[:34]}")
            continue
        if not os.path.exists(os.path.join(ROOT, mech)):
            missing.append((iid, mech))
        caught.append(iid)
        when = "now" if minutes == 0 else f"{minutes}m"
        print(f"{iid:9} {trigger:38} {when:>9}  {mech or '-'}")
    print(f"\n{len(caught)} of {len(rows)} incidents have a trigger; {len(blind)} would have "
          f"been invisible until a human looked")
    if missing:
        print("COVERAGE NAMES A MECHANISM THAT DOES NOT EXIST:")
        for iid, mech in missing:
            print(f"  {iid}: {mech}")
        return 1
    if INCIDENT_003_SILENCE_MINUTES < SILENCE_WINDOW_MINUTES:
        print(f"\nBUT: heartbeat's silence window is {SILENCE_WINDOW_MINUTES} min, so a "
              f"{INCIDENT_003_SILENCE_MINUTES}-minute silence like INC-003 does not fire it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
