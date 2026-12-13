#!/usr/bin/env python3
"""The stats step must never invent a number and never fail a build."""
import importlib.util
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ps", ROOT / "scripts" / "pcsev_stats.py")
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)

ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f" — {detail}"))
    ok = ok and cond


# Sums, not averages: the metric is a total over the window.
s = ps.summarize([["2026-12-01", "600", "40", "3", "1"], ["2026-12-02", "1200", "80", "2", "0"]])
check("minutes are summed", s["minutes_watched"] == 1800, s)
check("hours are the minutes / 60", s["hours_watched"] == 30.0, s)
check("subs gained and lost are separate", (s["subs_gained"], s["subs_lost"]) == (5, 1), s)
check("empty rows are 0, not an error", ps.summarize([])["hours_watched"] == 0.0)

# No token: a BLOCKED record, exit 0, and the file explains it.
with tempfile.TemporaryDirectory() as td:
    ps.OUT = Path(td) / "pcsev_stats.json"
    for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_CH4_REFRESH_TOKEN"):
        os.environ.pop(k, None)
    rc = ps.main(["pcsev_stats.py"])
    doc = json.loads(ps.OUT.read_text())
    check("no token exits 0", rc == 0, rc)
    check("no token is recorded as blocked, not ok", doc["status"] == "blocked", doc)
    check("the blocked record names the missing keys", "YT_CH4_REFRESH_TOKEN" in doc["reason"], doc)

check("the report asks for the YPP metrics", "estimatedMinutesWatched" in ps.report_url(28))
print("\n" + ("all checks passed" if ok else "FAILURES"))
raise SystemExit(0 if ok else 1)
