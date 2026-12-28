#!/usr/bin/env python3
"""Tests for scripts/af_daily_audit.py -- the 07:00 Bangkok sweep.

Every check is a pure function of the data the owning rail writes, so a fixture row is a
real input, not a mock. The cadence check is pinned to longform_cadence.count_today_local():
the two must agree on the same rows, because the publisher acts on the owner's answer.
"""
import datetime as dt
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import af_daily_audit as A  # noqa: E402
import longform_cadence  # noqa: E402
import longform_due  # noqa: E402

failures: list[str] = []
NOW = dt.datetime(2026, 12, 27, 12, 0, tzinfo=dt.timezone.utc)
TODAY = NOW.astimezone(A.BKK).date()


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


# 1. queue -- a picker with nothing to build is the failure that ran six days.
r = A.check_queue(0, "content/af_longform/ramakien_18/spec.json", "")
check(r["verdict"] == A.GREEN and "ramakien_18" in r["evidence"], "a spec in the queue is green")
r = A.check_queue(1, "", "no mural story queued")
check(r["verdict"] == A.RED and "no unbuilt spec" in r["evidence"], "an empty queue is red")

# 2. manifest -- published rows need their id, waiting rows need their file.
rows = [{"key": "a", "state": "published", "video_id": "v1"},
        {"key": "b", "state": "ready", "video_url": "https://x/y.mp4",
         "created": "2026-12-27T10:00:00Z"}]
check(A.check_manifest(rows, lambda u: True, NOW)["verdict"] == A.GREEN, "a clean manifest is green")
rows_bad = [{"key": "a", "state": "published", "video_id": None}]
check(A.check_manifest(rows_bad, None, NOW)["verdict"] == A.RED,
      "a published row with no video_id is red")
rows_gone = [{"key": "b", "state": "held_unwatched", "video_url": "https://x/y.mp4"}]
check(A.check_manifest(rows_gone, lambda u: False, NOW)["verdict"] == A.RED,
      "a waiting row whose release asset 404s is red")
check(A.check_manifest(rows_gone, lambda u: None, NOW)["verdict"] == A.GREEN,
      "an unreadable asset is unknown, not dead")
old = [{"key": "b", "state": "ready", "created": "2026-12-26T00:00:00Z"}]
check(A.check_manifest(old, None, NOW)["verdict"] == A.AMBER,
      "a row ready for more than 26 h is amber: the drain should have taken it")

# 3. cadence -- one long-form per Bangkok day, counted the way the publisher counts it.
sameday = [{"key": "x", "state": "published", "video_id": "vx",
            "published_at": "2026-12-26T17:04:35Z"},
           {"key": "y", "state": "published", "video_id": "vy",
            "published_at": "2026-12-27T03:00:00Z"}]
check(A.check_cadence(sameday[:1], TODAY)["verdict"] == A.GREEN, "one live today is green")
check(A.check_cadence(sameday, TODAY)["verdict"] == A.RED, "two live in one Bangkok day is red")
check(A.check_cadence(sameday, TODAY)["verdict"] == A.RED
      and longform_cadence.count_today_local(sameday, NOW) == 2,
      "the audit and longform_cadence agree on how many went live today")
check(A.check_cadence(sameday[:1], TODAY)["verdict"] == A.GREEN
      and longform_cadence.count_today_local(sameday[:1], NOW) == 1,
      "and they agree on one")
check(A.check_cadence([{"key": "x", "state": "published", "video_id": "vx",
                        "created": "2026-12-27T03:00:00Z"}], TODAY)["verdict"] == A.GREEN,
      "a row stamped only in `created` is not counted live (the stamp is published_at)")
check(A.check_cadence([{"key": "z", "state": "published", "published_at": "2026-12-27T03:00:00Z"}],
                      TODAY)["verdict"] == A.GREEN,
      "a row with no video_id is not live, exactly as the publisher counts it")

# 4. rails -- the owner decides whether a fire was missed; this check only reports it.
table_hourly = [({0, 1, 2, 3, 4, 5, 6}, set(range(24)), {0})]
state_ok = [{"rail": "pcsev-af", "table": table_hourly, "running": False,
             "last": {"conclusion": "success"},
             "last_success": NOW - dt.timedelta(minutes=20)}]
check(A.check_rails(state_ok, NOW, longform_due.should_dispatch)["verdict"] == A.GREEN,
      "a rail that fired twenty minutes ago is green")
state_missed = [{"rail": "pcsev-af", "table": table_hourly, "running": False,
                 "last": {"conclusion": "success"},
                 "last_success": NOW - dt.timedelta(hours=7)}]
check(A.check_rails(state_missed, NOW, longform_due.should_dispatch)["verdict"] == A.RED,
      "a rail whose fire came and went with no build is red")
state_failed = [{"rail": "pcsev-af", "table": table_hourly, "running": False,
                 "last": {"conclusion": "failure"}, "last_success": NOW}]
check(A.check_rails(state_failed, NOW, longform_due.should_dispatch)["verdict"] == A.RED,
      "a rail whose last run failed is red")
state_running = [{"rail": "pcsev-af", "table": table_hourly, "running": True,
                  "last": {"conclusion": "success"}, "last_success": NOW}]
r = A.check_rails(state_running, NOW, longform_due.should_dispatch)
check(r["verdict"] == A.GREEN and "in flight" in r["evidence"], "a rail in flight is not a miss")
state_repair = [{"rail": "pcsev-playlist", "table": [], "running": False,
                 "last": {"conclusion": "success"}, "last_success": NOW - dt.timedelta(days=5)}]
check(A.check_rails(state_repair, NOW, longform_due.should_dispatch)["verdict"] == A.GREEN,
      "a repair rail with no cron cannot be stale")
state_repair_bad = [{"rail": "pcsev-playlist", "table": [], "running": False,
                     "last": {"conclusion": "failure"}}]
check(A.check_rails(state_repair_bad, NOW, longform_due.should_dispatch)["verdict"] == A.RED,
      "but a repair rail whose last run failed is red")
check(A.check_rails(None, NOW, longform_due.should_dispatch)["verdict"] == A.BLOCKED,
      "no token is BLOCKED, never green")
# The monitor must read the grace that the rail's own dispatcher acts on, for every rail
# that has an owner -- not a second number written in this file.
for _rail in [r for r in A.AF_RAILS if r in longform_due.RAILS]:
    check(A.rail_grace(_rail) == longform_due.RAILS[_rail]["grace"],
          f"the audit uses {_rail}'s own grace ({longform_due.RAILS[_rail]['grace']} min)")
# The monitor must judge a rail by the grace that rail's own dispatcher acts on.
# Measured 2026-12-28: pcsev-drain's fire at 02:45Z was called RED at 90 min while
# rail-due's own log said "ok -- next fire 02:45Z is not due yet" (its grace is 120).
state_own_grace = [{"rail": "pcsev-af", "table": table_hourly, "running": False,
                    "last": {"conclusion": "success"}, "grace": 240, "backfilled": True,
                    "last_success": NOW - dt.timedelta(hours=3)}]
check(A.check_rails(state_own_grace, NOW, longform_due.should_dispatch)["verdict"] == A.GREEN,
      "a rail 2 h past its fire is green under its own 240 min grace, not red at a guessed 90")
state_no_owner = [{"rail": "pcsev-hourly", "table": table_hourly, "running": False,
                   "last": {"conclusion": "success"}, "grace": 90, "backfilled": False,
                   "last_success": NOW - dt.timedelta(minutes=20)}]
r = A.check_rails(state_no_owner, NOW, longform_due.should_dispatch)
check(r["verdict"] == A.RED and "no backfill" in r["evidence"],
      "a watched rail whose lost fire nothing backfills is red even when it just ran")
check(A.check_rails([{"rail": "pcsev-playlist", "table": [], "running": False,
                      "last": {"conclusion": "success"}, "backfilled": False}],
                    NOW, longform_due.should_dispatch)["verdict"] == A.GREEN,
      "a repair rail with no cron needs no owner (there is no fire to lose)")
check(A.check_rails([{"rail": "rail-due", "table": table_hourly, "running": False,
                      "last": {"conclusion": "success"}, "backfilled": False,
                      "last_success": NOW - dt.timedelta(minutes=10)}],
                    NOW, longform_due.should_dispatch)["verdict"] == A.GREEN,
      "rail-due cannot back itself up and is not red for it")

# 5. analytics -- the number the whole lane is judged on must be fresh.
check(A.check_analytics([], NOW)["verdict"] == A.BLOCKED, "no analytics snapshot is BLOCKED")
fresh_at = (dt.datetime.now() - dt.timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
fresh = [{"at": fresh_at, "channels": [{"channel": "ch4", "hours": 29.8, "subs_gained": 16}]}]
r = A.check_analytics(fresh, NOW)
check(r["verdict"] == A.GREEN and "ch4 29.8 h" in r["evidence"], "a fresh snapshot reports ch4")
stale_at = (dt.datetime.now() - dt.timedelta(hours=72)).strftime("%Y-%m-%d %H:%M")
stale = [{"at": stale_at, "channels": []}]
check(A.check_analytics(stale, NOW)["verdict"] == A.AMBER, "a snapshot older than 36 h is amber")

# 6. the report takes the worst verdict, and the wiring covers every check.
verdict, body = A.render(TODAY, [{"check": "a", "verdict": A.GREEN, "evidence": "x"},
                                {"check": "b", "verdict": A.AMBER, "evidence": "y"}])
check(verdict == A.AMBER and "| b | AMBER | y |" in body, "the report is the worst verdict and a table")
report = A.audit(ROOT, None, network=False, now=NOW)
names = [r["check"] for r in report["results"]]
check(names == ["queue", "manifest", "cadence", "rails", "analytics"], f"the sweep runs every check: {names}")
check(report["results"][3]["verdict"] == A.BLOCKED, "without network the rail history is BLOCKED and red")
verdict, _ = A.render(report["date"], report["results"])
check(verdict == A.BLOCKED, "a BLOCKED check makes the whole sweep BLOCKED, not green")

# 7. the CLI exits nonzero when the sweep is red, so a workflow step cannot pass silently.
proc = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "af_daily_audit.py"),
                       "--no-network"], capture_output=True, text=True,
                      stdin=subprocess.DEVNULL)
check(proc.returncode == 1 and "AF daily audit" in proc.stdout,
      "the CLI exits 1 on a red sweep and prints the report")

# 8. --issue without a token cannot publish, and says so instead of pretending it did.
env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
proc = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "af_daily_audit.py"),
                       "--no-network", "--issue"], capture_output=True, text=True,
                      env=env, stdin=subprocess.DEVNULL)
check(proc.returncode == 2 and "cannot open the issue" in proc.stderr,
      "--issue without a token exits 2 rather than reporting success")

print()
if failures:
    print(f"FAILED ({len(failures)} failures)")
    for f in failures:
        print("  -", f)
    raise SystemExit(1)
print("PASS: the 07:00 sweep turns each rail's own evidence into a verdict, and fails closed")
