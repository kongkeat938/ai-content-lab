#!/usr/bin/env python3
"""Every incident we have paid for must have a guard that still exists and still runs.

Memory is not enough: the agent that hit an incident is gone by the next session, and a
note in a markdown file cannot fail. This turns each incident into an assertion, so the
day a guard is deleted or renamed, the build says which incident just became unguarded.

    python3 scripts/test_incidents.py           # check the ledger
    python3 scripts/test_incidents.py --run     # also run each guard (slow)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "docs", "incidents.jsonl")
REQUIRED = ("id", "date", "symptom", "root_cause", "guard")


def main() -> int:
    run = "--run" in sys.argv
    rows = [json.loads(l) for l in open(LEDGER, encoding="utf-8") if l.strip()]
    bad, seen = [], set()
    for r in rows:
        missing = [k for k in REQUIRED if not r.get(k)]
        if missing:
            bad.append(f"{r.get('id', '?')}: missing {missing}")
            continue
        if r["id"] in seen:
            bad.append(f"{r['id']}: duplicate id")
        seen.add(r["id"])
        guard = os.path.join(ROOT, r["guard"])
        if not os.path.exists(guard):
            bad.append(f"{r['id']}: its guard {r['guard']} is gone -- that incident is "
                       f"unguarded again")
            continue
        if run:
            p = subprocess.run([sys.executable, guard], cwd=ROOT, capture_output=True,
                               text=True, timeout=300, stdin=subprocess.DEVNULL)
            if p.returncode != 0:
                bad.append(f"{r['id']}: {r['guard']} fails today\n    "
                           + (p.stdout or p.stderr).strip().splitlines()[-1:][0])
    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print(f"OK: {len(rows)} incidents, every one has a guard that exists"
          + (" and passes" if run else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
