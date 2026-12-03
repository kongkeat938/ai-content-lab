#!/usr/bin/env python3
"""A blind heartbeat must REFUSE, and a stale report must never be read as green."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import brain_wake  # noqa: E402


class FakeProc:
    def __init__(self, rc, text=""):
        self.returncode = rc
        self.stdout = text
        self.stderr = ""


def run_with(rc, writer, text=""):
    real = subprocess.run
    subprocess.run = lambda *a, **k: (writer(a[0][-1]) if writer else None) or FakeProc(rc, text)
    try:
        return brain_wake.heartbeat_state()
    finally:
        subprocess.run = real


def main() -> int:
    fails = []

    # 1. BLIND (exit 2, no file) must be an error that says BLIND, never a green.
    got = run_with(2, None, "BLIND: no GITHUB_TOKEN -- cannot see or wake anything")
    if not str(got.get("error") or "").startswith("BLIND"):
        fails.append("exit 2 was not reported as BLIND: %r" % got)

    # 2. A stale report left by an earlier run must not be trusted when this run is blind.
    stale = "/tmp/brain_wake_hb.json"
    with open(stale, "w", encoding="utf-8") as fh:
        json.dump({"measured_at": "2000-01-01T00:00:00+00:00", "rails": [], "asleep": []}, fh)
    got = run_with(2, None, "BLIND")
    if got.get("error") is None:
        fails.append("stale report was read as green on a blind run: %r" % got)

    # 3. A real report from a live run must pass through.
    def write_report(path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"measured_at": "2026-12-03T12:00:00+00:00", "rails": [], "asleep": []}, fh)

    got = run_with(0, write_report)
    if got.get("error") is not None or "rails" not in got:
        fails.append("a live report was not passed through: %r" % got)

    for f in fails:
        print("FAIL", f)
    print("OK test_brain_wake" if not fails else "FAILED test_brain_wake")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
