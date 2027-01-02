#!/usr/bin/env python3
"""The daily engine must be complete on paper before it can be trusted for weeks.

Measured 2026-12-02: every hole found that day was a missing LINK, not a broken step
-- a builder whose output nothing published, a watcher nothing poked, a publisher
with one channel in its matrix. So this checks the whole chain in one place.

K, 2027-01-02: PCSEV is the only channel, so the chain is now

  pcsev-af 02:17Z (build, uploads inline)  \
  pcsev-af 08:23Z + pcsev-drain (ready)     > rail-due watches all four
  pcsev-short-af 05:15Z (one Short)        /

and the dharma/genx builders must have NO cron: they are retired, and a retired rail
with a clock is how the previous scope came back four times in one day.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WF = os.path.join(ROOT, ".github", "workflows")

RETIRED = ("night-compilation.yml", "genx-longform.yml", "publish-shorts.yml",
           "publish-batch.yml", "grow-shorts-pool.yml", "motion-rail.yml", "covers-daily.yml")


def read(name: str) -> str:
    with open(os.path.join(WF, name), encoding="utf-8") as fh:
        return fh.read()


def crons(text: str) -> list[str]:
    return re.findall(r'-\s*cron:\s*"([^"]+)"', text)


def main() -> int:
    bad: list[str] = []
    build = read("pcsev-af.yml")
    drain = read("pcsev-drain.yml")
    short = read("pcsev-short-af.yml")
    watcher = read("rail-due.yml")

    table = crons(build)
    if not table:
        bad.append("pcsev-af has no cron: the only channel would build only when a human dispatches it")
    elif not any(c.split()[0] == "17" and c.split()[1] == "2" for c in table):
        bad.append(f"pcsev-af lost its 02:17Z daily build ({table})")
    elif not any(c.split()[1] == "8" for c in table):
        bad.append(f"pcsev-af lost its 08:23Z drain slot ({table}): a build a spent quota "
                   f"deferred would sit at state=ready for a day")
    if "Upload to PCSEV" not in build:
        bad.append("pcsev-af has no upload step: its build cannot go up")
    # The two gates that keep a green run from being a run that built nothing.
    if "Refuse to repeat a content set" not in build:
        bad.append("pcsev-af no longer refuses a set it already published")
    if "Refuse a length the runner cannot finish" not in build:
        bad.append("pcsev-af no longer refuses a length the runner cannot finish")

    if not crons(drain):
        bad.append("pcsev-drain has no cron: a deferred publish would never drain")
    if "Publish what an earlier run left ready" not in drain:
        bad.append("pcsev-drain no longer publishes a ready artifact")

    fires = crons(short)
    if len(fires) != 1:
        bad.append(f"pcsev-short-af does not fire once a day ({fires})")
    if "Upload to PCSEV" not in short:
        bad.append("pcsev-short-af has no upload step")

    for rail in ("pcsev-af", "pcsev-drain", "pcsev-short-af"):
        if f"- {rail}\n" not in watcher:
            bad.append(f"rail-due does not watch {rail}: a lost fire would go unnoticed")

    for name in RETIRED:
        if crons(read(name)):
            bad.append(f"{name} still has a cron: it produces for a channel K retired, and a "
                       f"scheduled rail is how the retired scope came back")

    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print("OK: PCSEV builds daily and drains twice, the Shorts rail fires once, rail-due watches "
          "all three, and no retired rail carries a cron")
    return 0


if __name__ == "__main__":
    sys.exit(main())
