#!/usr/bin/env python3
"""Every production rail must hand the watch on when it ends.

GitHub's cron drops fires with no trace, and the rail built to catch that (rail-due,
cron `7 * * * *`) produced zero runs at its first scheduled minute on 2026-12-02.
The only dependency-free defence is a chain: a builder dispatches the publisher, the
publisher dispatches the watcher. Then any run at all gives the watcher another
chance, and the watcher itself never doubles a live run.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOWS = os.path.join(os.path.dirname(HERE), ".github", "workflows")


def read(name: str) -> str:
    with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as fh:
        return fh.read()


def main() -> int:
    bad: list[str] = []
    pub = read("publish-batch.yml")
    # Parse the file: a substring check is fooled by `#workflow_run:` (the case factory
    # proved it in 30 seconds on 2026-12-03).
    # Parse the file. A substring check is fooled by `#workflow_run:`, and the case
    # factory proved it in 30 seconds on 2026-12-03. If the file does not parse at all,
    # that is a failure in itself: GitHub would refuse to run it.
    try:
        import yaml
        triggers = yaml.safe_load(read("rail-due.yml")).get(True) or {}
    except Exception as exc:  # noqa: BLE001
        bad.append(f"rail-due.yml is not valid YAML ({exc.__class__.__name__})")
        triggers = {"workflow_run": True}
    if "workflow_run" not in triggers:
        bad.append("rail-due has no `workflow_run` trigger: it depends on cron, which drops fires")
    if "gh workflow run rail-due.yml" not in pub:
        bad.append("publish-batch.yml never dispatches rail-due -- the chain is broken")
    if not re.search(r"^permissions:\n(?:.*\n)*?\s+actions:\s*write", pub, re.M):
        bad.append("publish-batch.yml has no `actions: write`, so the dispatch is a 403")
    for name in ("night-compilation.yml", "genx-longform.yml"):
        body = read(name)
        if "gh workflow run publish-batch.yml" not in body:
            bad.append(f"{name} never dispatches publish-batch -- its build cannot be published")
        if not re.search(r"^permissions:\n(?:.*\n)*?\s+actions:\s*write", body, re.M):
            bad.append(f"{name} has no `actions: write`")

    # Every rail that runs often must poke the watcher: measured 2026-12-03, rail-due
    # got no scheduled run for 8 hours and the night's Shorts went with it.
    for name in ("publish-shorts.yml", "grow-shorts-pool.yml"):
        body = read(name)
        if "gh workflow run rail-due.yml" not in body:
            bad.append(f"{name} never pokes rail-due -- a dropped fire stays dropped")
        if not re.search(r"^permissions:\n(?:.*\n)*?\s+actions:\s*write", body, re.M):
            bad.append(f"{name} has no `actions: write`")
    # A rail that can be dispatched by anyone must refuse to spin. Measured
    # 2026-12-22: publish-shorts and motion-rail started every ~2 minutes for 25
    # minutes, each run dying on the same exhausted quota.
    for name in ("publish-shorts.yml", "motion-rail.yml"):
        body = read(name)
        if "needs: guard" not in body:
            bad.append(f"{name} has no storm guard -- a looping dispatcher can spin it")
        elif "runs?per_page=100" not in body:
            bad.append(f"{name}'s guard does not count the rail's own runs")
        elif "allow=false" not in body:
            bad.append(f"{name}'s guard can never refuse (no allow=false path)")
        elif re.search(r"^  (shorts|motion):\n    runs-on:", body, re.M):
            bad.append(f"{name}'s publish job does not wait on the guard")
    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print("OK: builder -> publish-batch -> rail-due, every rail holds actions: write, "
          "and the fast rails refuse to spin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
