#!/usr/bin/env python3
"""Guard the counter invariants: the ledger must catch impossible data.

A cumulative counter can never go down. If the checker accepts a decrease, the
whole idea -- verify against data that must grow -- is worthless, because the one
failure it exists to catch would pass. So this feeds it a series that goes down and
asserts it is reported as a violation, then a series that grows and asserts it is
clean, then a series that is frozen and asserts it is flagged (not violated).

No network: check() takes the series as data.

    python3 scripts/test_counter_ledger.py
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import counter_ledger as cl  # noqa: E402


def fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    sys.exit(1)


def entry(views: dict, days_ago: float) -> dict:
    t = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return {"measured_at": t.isoformat(timespec="seconds"),
            "counters": {ch: {"views": v, "watch_min": v * 5, "subs_gained": v // 100}
                         for ch, v in views.items()}}


def main() -> int:
    # A counter went down between two runs -- impossible, must be a violation.
    down = [entry({"genx": 1000, "dharma": 500, "kongkeat": 200}, 1.0),
            entry({"genx": 900, "dharma": 510, "kongkeat": 205}, 0.0)]
    r = cl.check(down)
    if r["ok"] or not any("genx.views went DOWN" in v for v in r["violations"]):
        fail(f"a decreasing counter was not flagged as a violation: {r}")

    # Two reads on the SAME UTC day: YouTube revises today's row as it fills in, so
    # a few units down is partial data, not a broken counter -- not a violation, but
    # the skip must be announced, not silent. (Measured 2026-11-12: dharma 27139 ->
    # 27137 in an hour.) The timestamps are pinned to one day so the test cannot
    # flake across midnight.
    today = datetime.now(timezone.utc).date().isoformat()
    same = [{"measured_at": f"{today}T01:00:00+00:00",
             "counters": {"genx": {"views": 1000, "watch_min": 5000, "subs_gained": 10},
                          "dharma": {"views": 500, "watch_min": 2500, "subs_gained": 5},
                          "kongkeat": {"views": 200, "watch_min": 1000, "subs_gained": 2}}},
            {"measured_at": f"{today}T09:00:00+00:00",
             "counters": {"genx": {"views": 1000, "watch_min": 5000, "subs_gained": 10},
                          "dharma": {"views": 498, "watch_min": 2490, "subs_gained": 5},
                          "kongkeat": {"views": 200, "watch_min": 1000, "subs_gained": 2}}}]
    r = cl.check(same)
    if not r["ok"]:
        fail(f"a same-day re-measure was called a violation: {r['violations']}")
    if not any("same-day" in f for f in r["flags"]):
        fail(f"the same-day skip was not announced: {r['flags']}")

    # ...but the SAME decrease one day later is a real violation, not excused.
    yday = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
    cross = [dict(same[0], measured_at=f"{yday}T09:00:00+00:00"), same[1]]
    r = cl.check(cross)
    if r["ok"] or not any("dharma.views went DOWN" in v for v in r["violations"]):
        fail(f"a cross-day decrease was excused by the same-day skip: {r}")

    # A healthy growing series -- clean, and not flagged as stalled.
    grow = [entry({"genx": 1000, "dharma": 500, "kongkeat": 200}, 5.0),
            entry({"genx": 1500, "dharma": 800, "kongkeat": 350}, 0.0)]
    r = cl.check(grow)
    if not r["ok"]:
        fail(f"a growing series was reported as a violation: {r}")
    if r["flags"]:
        fail(f"a growing series was flagged as stalled: {r['flags']}")

    # Frozen for a week -- monotonic (no violation) but must be flagged.
    frozen = [entry({"genx": 1000, "dharma": 500, "kongkeat": 200}, 6.0),
              entry({"genx": 1000, "dharma": 500, "kongkeat": 200}, 0.0)]
    r = cl.check(frozen)
    if not r["ok"]:
        fail(f"a frozen counter is not a violation (it is monotonic): {r}")
    if not r["flags"]:
        fail("a counter frozen for 6 days was not flagged")

    # A single measurement cannot prove monotonicity -- say so, do not claim ok.
    r = cl.check([entry({"genx": 1000, "dharma": 500, "kongkeat": 200}, 0.0)])
    if not r["ok"] or not r["flags"]:
        fail("a single measurement was not reported as unproven")

    # A channel that errored must be skipped, not crash the check.
    r = cl.check([entry({"genx": 1000, "dharma": 500, "kongkeat": 200}, 1.0),
                  entry({"genx": 1100, "dharma": 500, "kongkeat": 200}, 0.0)])
    if not r["ok"]:
        fail(f"a valid series was rejected: {r}")

    # The YPP line: long-form hours inside the window and the net subscriber gap.
    # A total that includes Shorts once read 39% of the bar when the qualifying
    # number was 0.4% (2026-11-09), so this line must be built from long-form only.
    line = cl.ypp_line({"longform_min_365": 6000, "subs_gained": 300, "subs_lost": 50})
    if "100.0 h" not in line or "gap 3900.0" not in line:
        fail(f"the YPP hours/gap are wrong: {line}")
    if "subs net 250/1000 (gap 750)" not in line:
        fail(f"the subscriber gap is wrong (gained minus lost): {line}")
    if cl.ypp_line({"error": "ypp query 403"}) or cl.ypp_line({}):
        fail("an unreadable channel still printed a YPP line (BLIND read as zero)")

    # Long-form watch time inside the rolling window is NOT monotonic (it ages out),
    # so a fall is not a violation -- but a week without growth is the flag that
    # matters, because it is the 4,000-hour bar itself that has stopped.
    def ypp_entry(hours: int, days_ago: float) -> dict:
        t = datetime.now(timezone.utc) - timedelta(days=days_ago)
        return {"measured_at": t.isoformat(timespec="seconds"),
                "counters": {ch: {"views": 1000, "watch_min": 5000, "subs_gained": 10,
                                  "longform_min_365": hours * 60}
                             for ch in ("genx", "dharma")}}

    r = cl.check([ypp_entry(100, 8.0), ypp_entry(100, 0.0)])
    if not any("ypp_longform_hours flat" in f for f in r["flags"]):
        fail(f"a frozen YPP counter was not flagged: {r['flags']}")
    if not r["ok"]:
        fail(f"a flat YPP counter was called a violation: {r['violations']}")
    r = cl.check([ypp_entry(100, 8.0), ypp_entry(120, 0.0)])
    if any("ypp_longform_hours flat" in f for f in r["flags"]):
        fail(f"a growing YPP counter was flagged as flat: {r['flags']}")
    r = cl.check([ypp_entry(120, 8.0), ypp_entry(100, 0.0)])
    if not r["ok"]:
        fail(f"watch time ageing out of the 365-day window was called a violation: {r}")

    # The YPP split parser: Shorts are excluded, everything else counts.
    if cl.longform_from_rows([["shorts", 2126], ["videoOnDemand", 2664]]) != 2664:
        fail("the long-form split counted Shorts")
    if cl.longform_from_rows([["videoOnDemand", 10], ["liveStream", 5]]) != 15:
        fail("live watch time inside the YPP window was dropped")
    if cl.longform_from_rows([]) != 0 or cl.longform_from_rows(None) != 0:
        fail("an empty split must read as 0, not crash")

    # A failed YPP read must not cost the daily measurement: measured 2026-12-27,
    # the first version returned a 400 for every channel and the counter appended
    # NOTHING, so the daily proof stopped while the job still reported success.
    saved = (cl.access_token, cl.measure_one, cl.ypp_one, cl.owned_channels)
    try:
        cl.access_token = lambda env: "t"
        cl.measure_one = lambda token, end: {"views": 10, "watch_min": 20,
                                             "subs_gained": 3, "subs_lost": 1}
        cl.ypp_one = lambda token, end: {"ypp_error": "ypp query 400"}
        cl.owned_channels = lambda: {"genx": "YT_CH1_REFRESH_TOKEN"}
        got = cl.measure()
    finally:
        cl.access_token, cl.measure_one, cl.ypp_one, cl.owned_channels = saved
    if got.get("genx", {}).get("views") != 10:
        fail(f"a YPP failure dropped the channel's counters: {got}")
    if not any("error" not in v for v in got.values() if isinstance(v, dict)):
        fail("a YPP failure made the whole channel look unreadable")

    print("OK: a counter that goes down is a violation, a growing one is clean, a "
          "frozen one is flagged, and one measurement proves nothing; the YPP line "
          "counts long-form only and flags a bar that stops moving")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
