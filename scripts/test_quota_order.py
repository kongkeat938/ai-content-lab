#!/usr/bin/env python3
"""The day's quota must be spent on publishing before it is spent on upkeep.

Measured 2026-12-23..24: `ai-label` took 4,000 units at 08:05 and `covers-daily` 5,000
at 08:20 -- both minutes after the 08:00 UTC reset -- so the 17:30 publish (1,600) found
nothing left and went BLIND, and the 01:30 slot (17.5 h into the quota day) never once
succeeded. The rails are read from their own cron lines, so moving a slot cannot leave
this guard checking yesterday's schedule.

K, 2027-01-02: the publisher is now pcsev-drain + pcsev-af's drain slot (publish-shorts is
retired with dharma/genx), so the guard asks the question that still has a wrong answer:
at every publish fire, what has upkeep already spent today, and is there 1,600 units left
for the upload? The old form ("upkeep must come after the last publish") cannot hold with
a publisher that fires eight times a day, and covers-daily -- the rail that actually ate
the quota -- carries no cron any more.

A guard must be able to FAIL: `--selftest` feeds it a day where upkeep spends 9,000 units
before the first publish and expects a failure.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
sys.path.insert(0, HERE)

import longform_due as LD  # noqa: E402 -- one cron reader
import ai_label as AL  # noqa: E402 -- the account-wide budget it enforces

RESET_HOUR = 8           # the Data API quota day starts 08:00 UTC
DAILY_CAP = 10000        # the project's own Data API budget, per day
UPLOAD_UNITS = 1600      # one video insert
UPKEEP_MAX_UNITS = 3000  # per channel per day, at 50 units a write


def slots(workflow: str) -> list[int]:
    """Every scheduled fire, as minutes after the 08:00 UTC reset."""
    path = os.path.join(WORKFLOWS, workflow)
    out = []
    for _days, hours, minutes in LD.crons(path):
        for h in hours:
            for m in minutes:
                out.append(((h - RESET_HOUR) % 24) * 60 + m)
    return sorted(out)


def upkeep_units(workflow: str) -> int:
    """What a maintenance rail spends per run, from its own budget input."""
    path = os.path.join(WORKFLOWS, workflow)
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return 0
    import re
    m = re.search(r"default:\s*\"(\d+)\"", text)
    return int(m.group(1)) * 50 if m else 0


def check(pub: list[int], upkeep: dict[str, list[int]],
          budgets: dict[str, int]) -> list[str]:
    """At every publish fire, the day's upkeep must have left room for the upload."""
    bad = []
    if not pub:
        return ["the publisher has no schedule -- a deferred build never drains"]
    for f in pub:
        spent = sum(units for name, units in budgets.items()
                    for u in upkeep.get(name, []) if u < f)
        if spent + UPLOAD_UNITS > DAILY_CAP:
            bad.append(f"by {f // 60:02d}:{f % 60:02d} upkeep has spent {spent} units of "
                       f"{DAILY_CAP}; an upload needs {UPLOAD_UNITS} and would go BLIND")
    for name, units in budgets.items():
        if units > UPKEEP_MAX_UNITS:
            bad.append(f"{name} spends {units} units a run (cap {UPKEEP_MAX_UNITS})")
    return bad


def account_checks() -> list[str]:
    """The reserve must be read against the ACCOUNT, not one channel at a time.

    Measured 2026-12-27: two manual runs at 10:20 UTC, each seeing its own channel
    under the reserve, spent 6,000 units between them and left the evening publish
    short. A per-channel verdict would pass both of them again.
    """
    bad = []
    if AL.affordable({"ch1": 3300, "ch2": 3300}, 60) != 0:
        bad.append("two channels at 3,300 units each still label -- the reserve is "
                   "checked per channel, not per account")
    if AL.affordable({"ch1": 6000}, 60) != 12:
        bad.append("6,000 units booked leaves 600 before the reserve -- that is 12 "
                   "clips, and the clamp must say so instead of labelling 60")
    if AL.affordable({}, 40) != 40:
        bad.append("a fresh quota day refuses the default 40 clips")
    if AL.affordable({"ch1": 1000}, 60) != 60:
        bad.append("a channel with room is being clamped for no reason")
    return bad


def main() -> int:
    if "--selftest" in sys.argv:
        # Upkeep spending 9,000 units before the first publish must fail the guard.
        bad = check([600], {"ai-label.yml": [60]}, {"ai-label.yml": 9000})
        print("selftest:", "FAILS AS EXPECTED" if bad else "DID NOT FAIL")
        return 0 if bad else 1
    pub = sorted(set(slots("pcsev-drain.yml") + slots("pcsev-af.yml")))
    upkeep = {w: slots(w) for w in ("ai-label.yml", "covers-daily.yml")}
    budgets = {w: upkeep_units(w) for w in upkeep}
    bad = check(pub, upkeep, budgets) + account_checks()
    print(f"publish slots after the 08:00 reset: {[f'{f // 60:02d}:{f % 60:02d}' for f in pub]}")
    for name in upkeep:
        print(f"{name}: {[f'{f // 60:02d}:{f % 60:02d}' for f in upkeep[name]]} "
              f"= {budgets[name]} units/run")
    for b in bad:
        print("FAIL:", b)
    print("FAILED" if bad else "PASSED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
