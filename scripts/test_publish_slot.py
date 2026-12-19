#!/usr/bin/env python3
"""Two videos must never be scheduled for the same slot.

Measured 2026-11-30: two dharma long-forms (90 and 120 minutes) both went public at
19:30 Thai, because one publish-batch run scheduled every due entry at the same
publishAt. Two uploads in the same minute split the audience of the slot and read
as spam; the cadence is one long-form a day.

next_slot() must therefore return a slot that is (a) in the future, (b) not already
claimed by any entry, and (c) different for each of several entries scheduled in
the same run.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import publish_batch  # noqa: E402


WORKFLOW = os.path.join(os.path.dirname(HERE), ".github", "workflows", "publish-batch.yml")


def workflow_defaults_to_slot() -> list[str]:
    """A cron tick has no inputs, so the slot must be the workflow's own default.

    Measured 2026-12-18: three dharma long-forms went public in the same minute
    because `--publish-at` was only passed on a dispatch, never on a cron tick.
    """
    bad: list[str] = []
    text = open(WORKFLOW, encoding="utf-8").read()
    if 'PUB="slot"' not in text and "PUB=slot" not in text:
        bad.append("publish-batch.yml never defaults PUB to slot, so a cron tick uploads public")
    if "--publish-at $PUB" not in text:
        bad.append("publish-batch.yml no longer passes --publish-at to the publisher")
    return bad


def main() -> int:
    bad: list[str] = workflow_defaults_to_slot()
    now = datetime(2026, 12, 2, 6, 0, tzinfo=timezone.utc)   # 13:00 Thai
    # A video that already went public keeps its publish_at as a record; it must not
    # keep holding the day. Measured 2026-12-19: three live videos pushed dharma's
    # next slot to 2026-12-22.
    man_public = {"videos": [
        {"key": "a", "video_id": "x", "privacy": "public", "publish_at": "2026-12-02T12:30:00Z"},
        {"key": "b", "video_id": "y", "privacy": "public", "publish_at": "2026-12-03T12:30:00Z"}]}
    if publish_batch.next_slot(man_public, now) != "2026-12-02T12:30:00Z":
        bad.append("a public video still holds its slot: "
                   + publish_batch.next_slot(man_public, now))
    man_waiting = {"videos": [
        {"key": "c", "privacy": "private", "publish_at": "2026-12-02T12:30:00Z"}]}
    if publish_batch.next_slot(man_waiting, now) != "2026-12-03T12:30:00Z":
        bad.append("a file still waiting for its slot lost the day: "
                   + publish_batch.next_slot(man_waiting, now))
    man = {"videos": []}
    first = publish_batch.next_slot(man, now)
    if first != "2026-12-02T12:30:00Z":
        bad.append(f"the first slot today should be 12:30Z, got {first}")
    man["videos"].append({"key": "a", "publish_at": first})
    second = publish_batch.next_slot(man, now)
    if second == first:
        bad.append(f"a second entry got the same slot as the first ({first})")
    if second != "2026-12-03T12:30:00Z":
        bad.append(f"the second slot should be the next day, got {second}")

    late = datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc)  # 20:00 Thai, past today's slot
    third = publish_batch.next_slot({"videos": []}, late)
    if not third.startswith("2026-12-03"):
        bad.append(f"a slot in the past must roll to tomorrow, got {third}")

    for iso in (first, second, third):
        when = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if when.minute != 30 or when.hour != 12:
            bad.append(f"{iso} is not 12:30Z (19:30 Thai)")

    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print(f"OK: slots {first} then {second}; a run after the slot rolls to {third}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
