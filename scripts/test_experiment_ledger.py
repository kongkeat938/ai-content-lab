#!/usr/bin/env python3
"""The ledger must refuse a verdict it cannot back with a number, and must notice a
window that has closed. A ledger that accepts any verdict is a diary, not an experiment.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
fails = []


def run(args, ledger, samples):
    env = dict(os.environ)
    src = open(os.path.join(HERE, "experiment_ledger.py"), encoding="utf-8").read()
    src = src.replace('os.path.join(ROOT, "docs", "experiments.jsonl")', repr(ledger))
    src = src.replace('os.path.join(ROOT, "docs", "watch_hours.json")', repr(samples))
    p = tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8")
    p.write(src)
    p.close()
    return subprocess.run([sys.executable, p.name] + args, capture_output=True, text=True,
                          env=env, stdin=subprocess.DEVNULL)


tmp = tempfile.mkdtemp()
ledger = os.path.join(tmp, "exp.jsonl")
samples = os.path.join(tmp, "wh.json")
json.dump({"samples": [{"channels": {"dharma": {"retention_2min": 31.0}}}]}, open(samples, "w"))
row = {"id": "T1", "hypothesis": "h", "metric": "retention_2min", "channel": "dharma",
       "baseline": 25.0, "target": 35.0, "window_days": 1, "started": "2026-12-01",
       "status": "running"}
open(ledger, "w").write(json.dumps(row) + "\n")

r = run([], ledger, samples)
if r.returncode != 1:
    fails.append(f"a window that closed must exit 1, got {r.returncode}")
if "DUE" not in r.stdout:
    fails.append("a closed window must be reported as DUE")

r = run(["--verdict", "T1", "PASS"], ledger, samples)
if r.returncode != 0:
    fails.append(f"a verdict with a number must be accepted, got {r.returncode}: {r.stdout}")
closed = json.loads(open(ledger).read().strip())
if closed.get("result") != 31.0 or closed.get("verdict") != "PASS":
    fails.append(f"the verdict must record the measured number, got {closed}")

json.dump({"samples": [{"channels": {"dharma": {}}}]}, open(samples, "w"))
open(ledger, "w").write(json.dumps({**row, "id": "T2"}) + "\n")
r = run(["--verdict", "T2", "PASS"], ledger, samples)
if r.returncode != 2:
    fails.append(f"a verdict without a measurement must be refused, got {r.returncode}")

if fails:
    for f in fails:
        print("FAIL:", f)
    sys.exit(1)
print("OK: the ledger refuses unbacked verdicts and notices a closed window")
