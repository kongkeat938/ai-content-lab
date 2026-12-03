#!/usr/bin/env python3
"""An experiment is only an experiment if it ends in a number.

Being awake all day does not develop anything on its own: without a written hypothesis
and a verdict date, more hours produce more commits, not more knowledge. This ledger is
the queue that makes a wake-up useful -- it says what is being tested, what number
decides it, and whether the window has closed.

    python3 scripts/experiment_ledger.py            # status of every experiment
    python3 scripts/experiment_ledger.py --verdict ID PASS|FAIL   # record a verdict
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "docs", "experiments.jsonl")
SAMPLES = os.path.join(ROOT, "docs", "watch_hours.json")


def load() -> list[dict]:
    return [json.loads(l) for l in open(LEDGER, encoding="utf-8") if l.strip()]


def save(rows: list[dict]) -> None:
    with open(LEDGER, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def measured(metric: str, channel: str) -> float | None:
    """The newest sample of `metric` for `channel`, or None if it was never measured."""
    if not os.path.exists(SAMPLES):
        return None
    samples = json.load(open(SAMPLES, encoding="utf-8")).get("samples", [])
    for s in reversed(samples):
        v = (s.get("channels") or {}).get(channel, {}).get(metric)
        if v is not None:
            return float(v)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verdict", nargs=2, metavar=("ID", "PASS|FAIL"))
    a = ap.parse_args()
    rows = load()
    if a.verdict:
        vid, verdict = a.verdict[0], a.verdict[1].upper()
        for r in rows:
            if r["id"] == vid:
                now = measured(r["metric"], r["channel"])
                if now is None:
                    print(f"refusing a verdict on {vid}: {r['metric']} has never been measured")
                    return 2
                if verdict not in ("PASS", "FAIL"):
                    print("verdict must be PASS or FAIL")
                    return 2
                r.update({"status": "closed", "verdict": verdict, "result": now,
                          "closed": datetime.date.today().isoformat()})
                save(rows)
                print(f"{vid}: {verdict} -- {r['metric']} {now} vs target {r['target']}")
                return 0
        print(f"no experiment {vid}")
        return 1
    bad = 0
    today = datetime.date.today()
    for r in rows:
        if r["status"] != "running":
            print(f"closed  {r['id']} {r.get('verdict',''):4} {r['metric']} = {r.get('result')}")
            continue
        due = datetime.date.fromisoformat(r["started"]) + datetime.timedelta(days=r["window_days"])
        now = measured(r["metric"], r["channel"])
        left = (due - today).days
        state = "DUE" if left <= 0 else f"{left}d left"
        if left <= 0:
            bad += 1
        print(f"running {r['id']} {state:9} {r['metric']} now={now} target={r['target']}  "
              f"-- {r['hypothesis'][:60]}")
    if bad:
        print(f"\n{bad} experiment(s) past their window: record a verdict with --verdict")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
