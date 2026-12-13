#!/usr/bin/env python3
"""A zombie run must be reaped, and a healthy one must never be touched."""
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ld", ROOT / "scripts" / "longform_due.py")
ld = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ld)

ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f" — {detail}"))
    ok = ok and cond


now = datetime(2026, 12, 13, 14, 0, tzinfo=timezone.utc)


def run(hours_ago, status="in_progress", rid=1):
    return {"id": rid, "status": status,
            "created_at": (now - timedelta(hours=hours_ago)).isoformat().replace("+00:00", "Z")}


# The measured case: genx-longform, timeout 330 min, in_progress for 10 h.
z = ld.stale_runs([run(10.3)], 330, now)
check("a run past its own timeout is stale", len(z) == 1 and z[0][0]["id"] == 1, z)

check("a run inside its timeout is left alone", ld.stale_runs([run(4)], 330, now) == [])
check("a queued run is never cancelled", ld.stale_runs([run(20, status="queued")], 330, now) == [])
check("a completed run is never cancelled", ld.stale_runs([run(20, status="completed")], 330, now) == [])
check("the buffer keeps a just-timed-out run for one more pass",
      ld.stale_runs([run(5.6)], 330, now) == [])

check("timeout is read from the workflow", ld.run_timeout_minutes(
    str(ROOT / ".github/workflows/genx-longform.yml")) == 330)
check("a missing workflow falls back to a generous timeout",
      ld.run_timeout_minutes("/nonexistent.yml") == 360)

print("\n" + ("all checks passed" if ok else "FAILURES"))
raise SystemExit(0 if ok else 1)
