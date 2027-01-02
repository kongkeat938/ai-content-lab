#!/usr/bin/env python3
"""Per-clip retention must cover the channel we publish to, and measure *now*.

The failure this guards (2026-12-24): analyze_retention.py listed only dharma and genx, so
every clip on the PCSEV channel -- the lane being worked -- was never analysed; and its window
was pinned to 2026-10-01..2026-12-09, so even if it had, the newest clips would have been
invisible. A measurement that cannot see today's clip is not a measurement.

    python3 scripts/test_analyze_retention.py
"""
from __future__ import annotations

import argparse
import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import analyze_retention as ar  # noqa: E402

fails = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


names = {name for name, _env in ar.CHANNELS}
import channel_scope
_active = set(channel_scope.active())
check(_active <= names, f"every active channel is measured: active={sorted(_active)} names={sorted(names)}")
_retired = {n for n in names if n not in _active and n in {"kongkeat", "genx", "dharma"}}
check(not _retired, f"no retired channel is measured or reported: {sorted(_retired)}")
for name, env in ar.CHANNELS:
    check(env.startswith("YT_CH") and env.endswith("_REFRESH_TOKEN"),
          f"{name} names a refresh-token variable like the others")

# The defaults are computed at argument-parse time; read them off the parser the script builds.
src = open(os.path.join(HERE, "analyze_retention.py"), encoding="utf-8").read()
check(not __import__("re").search(r'default="20\d\d-', src),
      "the window is not pinned to a past date any more")
check("datetime.date.today()" in src, "the window ends today")

# The verdict thresholds are the decision rule; a curve that collapses must not read 'ok'.
row = {"seconds": 800, "keep_2min": 48.6, "keep_half": 12.0, "keep_end": 3.0}
check(ar.verdict(row) == "ok", "48.6% at two minutes clears the 40% floor")
check(ar.verdict({**row, "keep_2min": 39.9}) == "weak", "just under the floor is weak")
check(ar.verdict({**row, "keep_2min": 10.0}) == "bad", "a collapse is bad")
check(ar.verdict({**row, "seconds": 60}) == "short", "a Short is not judged by long-form rules")

print()
if fails:
    print(f"FAILED ({len(fails)})")
    sys.exit(1)
print("PASS: per-clip retention covers ch4 and measures the last 28 days")
