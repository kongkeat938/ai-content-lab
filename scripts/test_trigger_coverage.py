#!/usr/bin/env python3
"""Every incident on record must name a trigger -- or say plainly that nothing fires.

The failure this guards against is a coverage table that covers everything: it would look
like diligence and hide the incidents that still have no detector. INC-004 and INC-005 are
kept in the table with no mechanism for exactly that reason.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trigger_replay as T  # noqa: E402

ROOT = os.path.dirname(HERE)
ids = [json.loads(l)["id"] for l in open(os.path.join(ROOT, "docs", "incidents.jsonl"),
                                         encoding="utf-8") if l.strip()]
missing = [i for i in ids if i not in T.COVERAGE]
if missing:
    print(f"FAIL: no coverage entry for {missing}")
    sys.exit(1)

bad = [(i, mech) for i, (_, mech, _) in T.COVERAGE.items()
       if mech and not os.path.exists(os.path.join(ROOT, mech))]
if bad:
    print(f"FAIL: coverage names a mechanism that does not exist: {bad}")
    sys.exit(1)

blind = sorted(i for i, (_, mech, _) in T.COVERAGE.items() if mech is None)
if not blind:
    print("FAIL: a table where every incident is covered is a table that cannot tell the truth")
    sys.exit(1)

print("OK: {} incidents, {} with no mechanism today ({})".format(len(ids), len(blind), ", ".join(blind)))
