#!/usr/bin/env python3
"""One long-form a day per channel, counted in Bangkok time, and the gate can FAIL.

The count is fed by the channel's own uploads playlist, so it is true even when a rail
published without touching a manifest here. `count_today` is the whole rule; the API
call around it is thin on purpose, which is why this test can drive it with real data
shapes instead of a stub.

    python3 scripts/test_longform_cadence.py
"""
from __future__ import annotations

import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import longform_cadence as lc  # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


def item(iso: str, dur: str) -> dict:
    return {"publishedAt": iso, "duration": dur}


NOW = datetime.datetime(2026, 12, 22, 11, 0, tzinfo=datetime.timezone.utc)  # 18:00 Bangkok


def main() -> int:
    src = src_main = open(os.path.join(HERE, "publish_batch.py"), encoding="utf-8").read()
    check(lc._secs("PT13M11S") == 791, "a 13-minute duration parses")
    check(lc._secs("PT40S") == 40, "a 40-second duration parses")
    check(lc._secs("P1DT2H3M4S") == 93784, "a day-long duration parses")
    check(lc._secs("garbage") == 0, "an unparseable duration is 0, not a crash")

    day = [
        item("2026-12-22T00:41:00Z", "PT12M15S"),   # 07:41 Bangkok today
        item("2026-12-22T03:20:00Z", "PT11M5S"),    # 10:20 Bangkok today
    ]
    check(lc.count_today(day, NOW) == 2, "two long-forms today count as 2")
    check(lc.count_today([item("2026-12-22T03:20:00Z", "PT40S")], NOW) == 0,
          "a 40-second Short today does not count as long-form")
    # 17:30 UTC on the 21st is 00:30 Bangkok on the 22nd -- the boundary that makes
    # a naive UTC day wrong.
    check(lc.count_today([item("2026-12-21T17:30:00Z", "PT12M")], NOW) == 1,
          "00:30 Bangkok today counts (UTC date says yesterday)")
    check(lc.count_today([item("2026-12-21T16:30:00Z", "PT12M")], NOW) == 0,
          "23:30 Bangkok yesterday does not count")
    check(lc.count_today([], NOW) == 0, "an empty channel is 0")

    # An upload is not a release. Measured live 2026-12-27: g174 and g175 were
    # uploaded at 00:48 and 00:54 Bangkok as PRIVATE with publishAt in January, and
    # the gate counted them as "2 published today" -- refusing the whole day's
    # upload for a cadence breach that had not happened. The regression below is the
    # exact pair from the channel.
    scheduled = [
        {"publishedAt": "2026-12-27T00:48:00Z", "publishAt": "2027-01-04T12:30:00Z",
         "privacyStatus": "private", "duration": "PT8M46S"},
        {"publishedAt": "2026-12-27T00:54:00Z", "publishAt": "2027-01-05T12:30:00Z",
         "privacyStatus": "private", "duration": "PT8M54S"},
    ]
    check(lc.count_today(scheduled, NOW) == 0,
          "two private uploads waiting for January slots are not published today")
    # ...and when one of them really goes live on its slot day, it counts.
    now_slot = datetime.datetime(2027, 1, 4, 13, 0, tzinfo=datetime.timezone.utc)  # 20:00 Bangkok
    check(lc.count_today(scheduled, now_slot) == 1,
          "the slot day counts the release, and only that one")
    check(lc.release_at(scheduled[0]).day == 4,
          "release_at prefers publishAt over the upload stamp")

    # The lag-free half: our own manifest. Measured 2026-12-24, the drain published two
    # long-forms in one run because the uploads playlist still showed zero when the second
    # row was checked.
    rows = [{"video_id": "a", "published_at": "2026-12-22T08:14:00Z"},   # 15:14 Bangkok, today
            {"video_id": "b", "published_at": "2026-12-21T20:00:00Z"},   # 03:00 Bangkok, today
            {"video_id": None, "published_at": "2026-12-22T08:00:00Z"},  # not live yet
            {"video_id": "c"}]                                           # no timestamp
    check(lc.count_today_local(rows, NOW) == 2,
          "the local counter sees today's uploads by Bangkok date and skips rows without an id")
    check(lc.count_today_local([], NOW) == 0, "an empty manifest is 0")
    # Same rule for the manifest: a row scheduled for January is not today's release,
    # even though its upload stamp is today.
    check(lc.count_today_local([{"video_id": "z", "published_at": "2026-12-27T00:48:00Z",
                                 "publish_at": "2027-01-04T12:30:00Z"}], NOW) == 0,
          "a manifest row scheduled for a future slot does not count as today")
    check(lc.now_stamp().endswith("Z") and len(lc.now_stamp()) == 20,
          "now_stamp writes the 20-char Z form the manifest reads back")
    check("count_today_local" in src_main,
          "publish_batch takes the max of the playlist and its own manifest")

    # A date-only stamp parses NAIVE and used to raise on every comparison, which
    # turned the cadence gate BLIND on genx's own manifest (measured 2026-12-27).
    check(lc.count_today_local([{"video_id": "d", "published_at": "2026-12-22"}], NOW) == 1,
          "a date-only published_at is read as UTC, not a crash")
    check(lc.count_today_local([{"video_id": "d", "published_at": "2026-12-05"}], NOW) == 0,
          "a date-only stamp from an old day does not count as today")

    # The gate must be wired: a publisher that stops asking must go red.

    check("longform_cadence" in src and "max_per_day" in src,
          "publish_batch asks the cadence gate before it uploads")
    m = re.search(r'--max-per-day",\s*type=int,\s*default=(\d+)', src)
    check(bool(m) and int(m.group(1)) == 1, "the default is one long-form a day")

    # A deferral is the rail working; a refusal is not. Measured 2026-12-27: the
    # cadence deferral exited 3 and turned the whole publish run red.
    wf = open(os.path.join(os.path.dirname(HERE), ".github", "workflows",
                           "publish-batch.yml"), encoding="utf-8").read()
    check('if [ "$rc" = "3" ]' in wf,
          "the workflow recognises EXIT_WAITING and does not call it a failure")
    check("exit $rc" in wf,
          "a real failure (1) or a HELD clip (4) still fails the run")

    print()
    if failures:
        print(f"FAILED ({len(failures)} failures)")
        return 1
    print("PASS: the daily long-form gate counts in Bangkok time and is wired in")
    return 0


if __name__ == "__main__":
    sys.exit(main())
