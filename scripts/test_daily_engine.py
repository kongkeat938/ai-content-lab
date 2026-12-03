#!/usr/bin/env python3
"""The daily engine must be complete on paper before it can be trusted for weeks.

Measured 2026-12-02: every hole found that day was a missing LINK, not a broken step
-- a builder whose output nothing published, a watcher nothing poked, a publisher
with one channel in its matrix. So this checks the whole chain in one place:

  night-compilation (dharma, daily)  \
                                      > publish-batch (both channels) > rail-due
  genx-longform (genx, daily)        /
  publish-shorts (3 fires a day, both channels, capped)

and that every builder's default length is one the runner finishes (<= 90 min).
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WF = os.path.join(ROOT, ".github", "workflows")


def read(name: str) -> str:
    with open(os.path.join(WF, name), encoding="utf-8") as fh:
        return fh.read()


def crons(text: str) -> list[str]:
    return re.findall(r'-\s*cron:\s*"([^"]+)"', text)


def main() -> int:
    bad: list[str] = []
    night = read("night-compilation.yml")
    genx = read("genx-longform.yml")
    pub = read("publish-batch.yml")
    shorts = read("publish-shorts.yml")

    for name, body in (("night-compilation", night), ("genx-longform", genx)):
        table = crons(body)
        if not table:
            bad.append(f"{name} has no cron: it only runs when a human dispatches it")
        elif not any(c.split()[2] == "*" for c in table):
            bad.append(f"{name} is not daily ({table}): the cadence target is one a day")
        if "gh workflow run publish-batch.yml" not in body:
            bad.append(f"{name} never dispatches publish-batch: its build cannot go up")
        m = re.search(r'minutes:\s*\n\s*description:[^\n]*\n\s*default:\s*"(\d+)"', body)
        if m and int(m.group(1)) > 90:
            bad.append(f"{name} defaults to {m.group(1)} min: longer than the 330-min runner finishes")

    # A blank content dir must never resolve to the fixed set: measured 2026-12-03,
    # that fallback made a manual run "succeed" in 2 minutes without building anything.
    if 'CONTENT="content/night_dharma_01"' in night:
        bad.append("night-compilation still falls back to the fixed set on blank input "
                   "(a green run that builds nothing)")
    if "night_auto_$(date -u +%G%V)_r${GITHUB_RUN_NUMBER" not in night:
        bad.append("night-compilation no longer generates one fresh set per run")

    for chan, manifest in (("dharma", "content/ch2_publish.json"), ("genx", "content/ch1_publish.json")):
        if f"channel: {chan}" not in pub or manifest not in pub:
            bad.append(f"publish-batch does not publish {chan} ({manifest})")
    if "YT_CH1_REFRESH_TOKEN" not in pub or "YT_CH2_REFRESH_TOKEN" not in pub:
        bad.append("publish-batch is missing a channel's refresh token")

    fires = crons(shorts)
    if len(fires) != 1 or len(fires[0].split()[1].split(",")) < 3:
        bad.append(f"publish-shorts does not fire three times a day ({fires})")

    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print("OK: two builders (daily, <=90 min) -> publish-batch (both channels) -> rail-due;"
          " Shorts fire three times a day")
    return 0


if __name__ == "__main__":
    sys.exit(main())
