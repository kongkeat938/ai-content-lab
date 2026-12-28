#!/usr/bin/env python3
"""The watch-hours ledger may only ever grow, and a push that shrinks it must be visible.

Measured 2026-12-28: `content/analytics_ledger.json`'s last commit was a *memory* commit whose
copy held 11 snapshots, newest 27 Dec 15:35 -- while the audit two hours earlier had read a
28 Dec 05:05 snapshot. A stale working tree was pushed over the analytics rail and the number the
whole lane is judged on lost samples, with every check still GREEN.

This test builds the situation with real git history (no mocks): a healthy append must be quiet,
a stale overwrite must be RED.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import af_daily_audit as A  # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
NOW = datetime(2026, 12, 28, 6, 30, tzinfo=timezone.utc)

with tempfile.TemporaryDirectory() as tmp:
    def git(*a: str) -> None:
        subprocess.run(["git", *a], cwd=tmp, capture_output=True, text=True, check=True,
                        env=ENV, stdin=subprocess.DEVNULL)

    os.makedirs(f"{tmp}/content")
    led = Path(tmp) / "content" / "analytics_ledger.json"
    git("init", "-q")

    def write(snaps: list[str], msg: str) -> None:
        led.write_text(json.dumps({"snapshots": [{"at": s} for s in snaps]}), encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", msg)

    write(["2026-12-27 11:10", "2026-12-27 15:35", "2026-12-28 05:05"], "the rail appends")
    check(A.ledger_went_backwards(tmp) in (None, 0), "the first version has nothing to compare and is not an alarm")

    write(["2026-12-27 11:10", "2026-12-27 15:35"], "a stale tree lands")
    check(A.ledger_went_backwards(tmp) == 1, f"the overwrite is counted ({A.ledger_went_backwards(tmp)})")
    v = A.check_analytics(json.loads(led.read_text())["snapshots"], NOW, lost=A.ledger_went_backwards(tmp))
    check(v["verdict"] == A.RED and "REMOVED 1 snapshot" in v["evidence"], f"a loss turns the check red ({v['verdict']})")

    write(["2026-12-27 11:10", "2026-12-27 15:35", "2026-12-28 05:05", "2026-12-28 06:20"], "the rail appends again")
    check(A.ledger_went_backwards(tmp) == 0, "a healthy append is quiet")
    v = A.check_analytics(json.loads(led.read_text())["snapshots"], NOW, lost=0)
    check(v["verdict"] == A.GREEN, f"a fresh, growing ledger is green ({v['verdict']})")

print()
if failures:
    print(f"FAILED ({len(failures)})")
    for f in failures:
        print("  -", f)
    raise SystemExit(1)
print("PASS: the ledger can only grow; an overwrite is RED instead of a silent loss")
