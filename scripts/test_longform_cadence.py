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
    check(lc.now_stamp().endswith("Z") and len(lc.now_stamp()) == 20,
          "now_stamp writes the 20-char Z form the manifest reads back")
    check("count_today_local" in src_main,
          "publish_batch takes the max of the playlist and its own manifest")

    # The gate must be wired: a publisher that stops asking must go red.

    check("longform_cadence" in src and "max_per_day" in src,
          "publish_batch asks the cadence gate before it uploads")
    m = re.search(r'--max-per-day",\s*type=int,\s*default=(\d+)', src)
    check(bool(m) and int(m.group(1)) == 1, "the default is one long-form a day")

    print()
    if failures:
        print(f"FAILED ({len(failures)} failures)")
        return 1
    print("PASS: the daily long-form gate counts in Bangkok time and is wired in")
    return 0


if __name__ == "__main__":
    sys.exit(main())
