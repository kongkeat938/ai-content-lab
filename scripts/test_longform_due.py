#!/usr/bin/env python3
"""The long-form dispatcher must fire on a lost build and stay quiet otherwise.

A guard that only checks "it dispatches when late" proves nothing; the expensive
failure is the other direction -- a rail that dispatches a 5-hour 4K build every
6 h because the window is too tight. Both directions are asserted here, and the
workflow itself is checked for the two properties that keep it safe.

    python3 scripts/test_longform_due.py
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import longform_due as D  # noqa: E402

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


# A synthetic Mon-Fri 02:17 rail, so these cases do not change when the real
# cadence does; the real file is checked separately below.
MON_FRI = [({1, 2, 3, 4, 5}, {2}, {17})]


def cases() -> list[str]:
    out = []
    monday = datetime(2026, 11, 30, 2, 17, tzinfo=timezone.utc)
    # A Tuesday fire came and went with no build: due once the grace is over.
    due, why = D.should_dispatch(monday, datetime(2026, 12, 1, 4, 0, tzinfo=timezone.utc),
                                 running=False, table=MON_FRI)
    if not due:
        out.append(f"a missed weekday fire did not dispatch ({why})")
    # The same fire, still inside the grace: quiet.
    due, why = D.should_dispatch(monday, datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc),
                                 running=False, table=MON_FRI)
    if due:
        out.append(f"dispatched inside the grace after a fire ({why})")
    # The normal Fri -> Mon weekend must never look late.
    friday = datetime(2026, 11, 27, 2, 17, tzinfo=timezone.utc)
    for when in (datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc),
                 datetime(2026, 11, 30, 2, 17, tzinfo=timezone.utc)):
        due, why = D.should_dispatch(friday, when, running=False, table=MON_FRI)
        if due:
            out.append(f"the weekend gap dispatched at {when:%a %H:%M} ({why})")
    # A build that already started is never doubled.
    due, why = D.should_dispatch(monday, datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc),
                                 running=True, table=MON_FRI)
    if due:
        out.append(f"dispatched while a build was already running ({why})")
    due, why = D.should_dispatch(None, NOW, running=False, table=MON_FRI)
    if not due:
        out.append(f"a rail with no successful build did not dispatch ({why})")
    # With no readable cron the fixed window is the fallback, and it must still
    # sit above the 72 h weekend gap plus a full build and below a four-day silence.
    due, why = D.should_dispatch(NOW - timedelta(hours=90), NOW, running=False, table=[])
    if not due:
        out.append(f"the fallback window did not dispatch a 90 h gap ({why})")
    due, why = D.should_dispatch(NOW - timedelta(hours=10), NOW, running=False, table=[])
    if due:
        out.append(f"the fallback window dispatched a 10 h gap ({why})")
    if D.crons(os.path.join(D.WORKFLOWS, "no-such-rail.yml")):
        out.append("a missing workflow still parsed as having a cron")
    if not (72 + 5.5 < D.WINDOW_H <= 96):
        out.append(f"WINDOW_H={D.WINDOW_H} h cannot cover the 72 h weekend gap plus a "
                   f"full build while still catching a lost day")
    return out


def real_cadence_problems() -> list[str]:
    """The dispatcher must read the rail's OWN cron, not a remembered window."""
    out = []
    table = D.crons()
    if not table:
        out.append(f"no cron could be read from {D.WORKFLOW}; the dispatcher would "
                   f"fall back to a fixed window and miss a lost weekday build")
        return out
    src = open(D.WORKFLOW, encoding="utf-8").read()
    n = len(re.findall(r'-\s*cron:', src))
    if len(table) != n:
        out.append(f"parsed {len(table)} cron lines but the workflow has {n}")
    nxt = D.next_fire(datetime(2026, 12, 2, 2, 17, tzinfo=timezone.utc), table)
    if nxt is None:
        out.append("the parsed cron never fires inside 8 days")
    return out


def workflow_problems() -> list[str]:
    path = os.path.join(ROOT, ".github", "workflows", "rail-due.yml")
    if not os.path.exists(path):
        return ["rail-due.yml is gone -- nothing notices a dropped build or Short"]
    src = open(path, encoding="utf-8").read()
    out = []
    if not re.search(r"^\s*- cron:", src, re.M):
        out.append("rail-due has no cron, so it can only be run by hand")
    if "--dispatch" not in src:
        out.append("rail-due never dispatches; it would report and do nothing")
    if "actions: write" not in src:
        out.append("rail-due lacks actions: write, so the dispatch would 403")
    if re.search(r"^\s*push:", src, re.M):
        out.append("rail-due triggers on push; it must run on its own clock")
    # Every rail it watches must actually be in the script's table, or the rail
    # is silently unwatched.
    for rail in ("pcsev-af", "pcsev-drain"):
        if rail not in src and rail not in open(os.path.join(HERE, "longform_due.py"),
                                                encoding="utf-8").read():
            out.append(f"{rail} is not in the due table")
    return out


def check_cron_fields() -> list[str]:
    """Every cron shape the rails actually use must parse.

    Measured 2026-12-02: publish-batch's `17 */3 * * *` crashed the watcher with
    ValueError on the step value, and rail-due exited 1 after dispatching the first
    two rails -- the third rail was never checked.
    """
    bad: list[str] = []
    cases = {
        "*/3": {0, 3, 6, 9, 12, 15, 18, 21},
        "1,9,17": {1, 9, 17},
        "1-5": {1, 2, 3, 4, 5},
        "0-20/6": {0, 6, 12, 18},
        "*": set(range(24)),
    }
    for spec, want in cases.items():
        try:
            got = D._field(spec, 0, 23)
        except Exception as exc:  # noqa: BLE001 - a crash is the failure
            bad.append(f"{spec!r} raised {type(exc).__name__}: {exc}")
            continue
        if got != want:
            bad.append(f"{spec!r} parsed as {sorted(got)}, expected {sorted(want)}")
    # The rails that still carry a cron (K, 2027-01-02: one channel, so the dharma/genx rails
    # lost theirs and cannot exercise this parser any more).
    for name in ("pcsev-af.yml", "pcsev-drain.yml", "pcsev-hourly.yml", "watch-hours.yml"):
        try:
            table = D.crons(os.path.join(D.WORKFLOWS, name))
        except Exception as exc:  # noqa: BLE001 - the point is that it must not raise
            bad.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        if not table:
            bad.append(f"{name}: no cron parsed")
    return bad


def state_problems() -> list[str]:
    """A run waiting on a concurrency group is `pending`, not `queued`.

    Measured 2026-12-13: rail-due saw no running run, dispatched publish-shorts,
    and GitHub cancelled the pending run it had just created -- three dispatches
    in two minutes and no upload. Any non-completed status must count as busy.
    """
    out: list[str] = []
    real = D._gh
    D._gh = lambda path: {"workflow_runs": [
        {"status": "pending", "conclusion": None,
         "created_at": "2026-12-13T00:30:00Z"},
        {"status": "completed", "conclusion": "success",
         "created_at": "2026-12-10T11:43:00Z"},
    ]}
    try:
        when, running = D._state(1)
    finally:
        D._gh = real
    if not running:
        out.append("a pending run did not count as running; rail-due would dispatch "
                   "a second run that cancels it")
    if when is None:
        out.append("the completed success was not read as the last success")
    return out


def aux_run_problems() -> list[str]:
    """A side run is not a build. On 2026-12-15 a 09:12 covers run reset the pcsev-af clock,
    so the day's dropped 02:17 build looked served and was never backfilled."""
    out = []
    real = D._gh
    D._gh = lambda path: {"workflow_runs": [
        {"id": 1, "status": "completed", "conclusion": "success",
         "created_at": "2026-12-15T09:12:00Z", "display_title": "aux: covers"},
        {"id": 2, "status": "completed", "conclusion": "success",
         "created_at": "2026-12-14T02:17:00Z", "display_title": "build: pcsev"},
    ]}
    try:
        when, running = D._state(1)
    finally:
        D._gh = real
    if when is None or when.date() != datetime(2026, 12, 14, tzinfo=timezone.utc).date():
        out.append("an aux (covers) run was counted as the last build, so a dropped "
                   "daily build stays invisible")
    if running:
        out.append("an aux run counted as a build in flight")
    return out


def backoff_problems() -> list[str]:
    """A broken rail must stay red, not be re-dispatched on every tick.

    Measured 2026-12-19: pcsev-af failed four times in seven minutes with "no mural
    story queued", because a rail whose last run failed is still "due".
    """
    out = []
    now = datetime(2026, 12, 19, 1, 0, tzinfo=timezone.utc)
    def run(conclusion, created, updated):
        return {"status": "completed", "conclusion": conclusion,
                "created_at": created, "updated_at": updated}
    if D.recent_failure_age(
            [run("failure", "2026-12-19T00:57:00Z", "2026-12-19T00:58:00Z")], now) is None:
        out.append("a failure two minutes ago did not trigger the backoff")
    if D.recent_failure_age(
            [run("success", "2026-12-19T00:57:00Z", "2026-12-19T00:58:00Z")], now) is not None:
        out.append("a success triggered the backoff")
    if D.recent_failure_age(
            [run("cancelled", "2026-12-19T00:57:00Z", "2026-12-19T00:58:00Z")], now) is not None:
        out.append("a superseded run triggered the backoff")
    if D.recent_failure_age(
            [run("failure", "2026-12-18T20:00:00Z", "2026-12-18T20:01:00Z")], now) is not None:
        out.append("a five-hour-old failure still blocks the dispatch")
    if D.recent_failure_age(
            [run("success", "2026-12-19T00:40:00Z", "2026-12-19T00:41:00Z"),
             run("failure", "2026-12-19T00:57:00Z", "2026-12-19T00:58:00Z")], now) is None:
        out.append("the newest run must decide, not any older success")
    return out


def dispatch_cap_problems() -> list[str]:
    """A rail already woken three times in an hour must not be woken again.

    Measured 2026-12-22: publish-shorts and motion-rail were dispatched every ~2
    minutes for 25 minutes, every run dying on the same exhausted quota.
    """
    out = []
    now = datetime(2026, 12, 22, 23, 0, tzinfo=timezone.utc)

    def run(minutes_ago):
        when = now - timedelta(minutes=minutes_ago)
        return {"created_at": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "status": "completed"}

    if D.dispatches_in_window([run(5), run(15), run(25)], now) != 3:
        out.append("three runs in the last half hour were not counted")
    if D.dispatches_in_window([run(5), run(90)], now) != 1:
        out.append("a run outside the window was counted")
    if D.dispatches_in_window([{"created_at": "not a date"}], now) != 0:
        out.append("an unparseable timestamp was counted")
    if D.MAX_DISPATCHES_PER_HOUR < 2:
        out.append("the dispatch cap is set so low that a lost fire can never be retried")
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "longform_due.py"), encoding="utf-8").read()
    if "woke >= MAX_DISPATCHES_PER_HOUR" not in src:
        out.append("check() does not enforce the dispatch cap")
    return out


def queue_depth_problems() -> list[str]:
    """A deep queue means the next build waits days: refuse to spend the render.

    Measured 2026-12-27, the dharma queue reached 2027-01-06 while two builds a
    day ran against one release a day.
    """
    out = []
    now = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
    queued = {"videos": [
        {"key": "a", "publish_at": "2026-12-28T12:30:00Z"},
        {"key": "b", "publish_at": "2027-01-04T12:30:00Z"},
        {"key": "c", "publish_at": "2026-12-20T12:30:00Z"},   # already released
        {"key": "d", "publish_at": "2027-01-09T12:30:00Z", "state": "withdrawn"},
        {"key": "e"},
    ]}
    depth, last = D.queue_depth(queued, now)
    if depth != 2:
        out.append("the queue depth is wrong (released/withdrawn/no-slot rows must "
                   f"not count): {depth}")
    if last != "2027-01-04":
        out.append(f"the last slot is wrong: {last}")
    if D.queue_depth({}, now) != (0, ""):
        out.append("an empty manifest is not a deep queue")
    if D.QUEUE_MAX_DAYS < 3:
        out.append("a queue guard that trips at one or two days would starve the rail")
    return out


def monitor_backfill_problems() -> list[str]:
    """Every rail the 07:00 audit watches must have a backfill owner in RAILS.

    Measured 2026-12-28: `pcsev-hourly` (cron `7 * * * *`) was in
    af_daily_audit.AF_RAILS but not in this table, so the audit called its lost fires
    red while rail-due had nothing to dispatch -- the series sat 5 h (last line
    02:40Z, fires 00:07/01:07/02:07/03:07 all dropped). A monitor red that no actor
    can clear is a false alarm that hides the real one.

    The set is swept from the audit's own list and each workflow's own cron, never
    hardcoded: a rail with no cron is a repair rail (nothing to backfill), and
    rail-due cannot wake itself without a second copy of itself.
    """
    import af_daily_audit as A

    bad: list[str] = []
    for rail in A.AF_RAILS:
        table = D.crons(os.path.join(ROOT, ".github", "workflows", f"{rail}.yml"))
        if not table or rail == "rail-due":
            continue
        if rail not in D.RAILS:
            bad.append(f"{rail} has a cron and is watched by the audit but no rail "
                       f"backfills its lost fire")
    for rail in D.RAILS:
        table = D.crons(os.path.join(ROOT, ".github", "workflows", f"{rail}.yml"))
        if not table:
            bad.append(f"{rail} is in RAILS but its workflow has no cron to backfill")
        if D.RAILS[rail]["grace"] < 30:
            bad.append(f"{rail} grace {D.RAILS[rail]['grace']} min is under half an hour")
    return bad


def counter_backfill_problems() -> list[str]:
    """Every workflow that commits docs/counters.jsonl must have a backfill owner.

    Measured 2026-12-29: `counter-ledger`'s 04:43Z fire produced no run (last run
    2026-12-28T13:39Z) and the rail was in no roster at all -- no monitor watched it and
    rail-due had nothing to dispatch, so the North Star number (watch-hours) could stand
    still for a day with nothing red. Swept from the workflows, never hardcoded.
    """
    bad: list[str] = []
    wfdir = os.path.join(ROOT, ".github", "workflows")
    for name in sorted(os.listdir(wfdir)):
        if not name.endswith(".yml"):
            continue
        with open(os.path.join(wfdir, name), encoding="utf-8") as fh:
            text = fh.read()
        if "docs/counters.jsonl" not in text:
            continue
        rail = name[:-4]
        if rail not in D.RAILS:
            bad.append(f"{rail} commits the counter ledger but no rail backfills "
                       f"its lost fire")
    return bad


def manifestless_dispatch_problems() -> list[str]:
    """A rail that declares no manifest must still be dispatchable.

    K's audit question, 2026-12-29: `counter-ledger` has no `manifest`, so which reads of it
    are guarded? `check()` touches the manifest in exactly one place --
    `_load_manifest(conf.get("manifest", ""))` -> `{}` -> `queue_depth` returns 0. That holds
    only while every read keeps its default, so this exercises the WHOLE dispatch path with
    the network stubbed: a KeyError on `conf["manifest"]` or a crash in `queue_depth` shows up
    here instead of in rail-due, where it would stop every other repair.
    """
    import io
    import json as _json
    import urllib.request
    from contextlib import redirect_stdout

    bad: list[str] = []
    keep = (D._workflow_id, D._state, D._gh, D._recent_failure, urllib.request.urlopen)
    sent: dict = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b""

    def _fake_urlopen(req, timeout=0):
        sent["body"] = req.data
        return _Resp()

    try:
        D._workflow_id = lambda target="x": 1
        D._state = lambda wid: (None, False)          # nothing on record -> DUE
        D._gh = lambda path: {"workflow_runs": []}
        D._recent_failure = lambda wid: None
        urllib.request.urlopen = _fake_urlopen
        with redirect_stdout(io.StringIO()):
            rc = D.check("counter-ledger", True)
    except Exception as exc:                          # noqa: BLE001 - the point is to catch it
        bad.append(f"dispatching a manifest-less rail raised {type(exc).__name__}: {exc}")
        rc = None
    finally:
        (D._workflow_id, D._state, D._gh, D._recent_failure,
         urllib.request.urlopen) = keep
    if rc not in (0, None):
        bad.append(f"check() returned {rc} for a manifest-less rail")
    if _json.loads(sent.get("body") or b"{}") != {"ref": "main", "inputs": {}}:
        bad.append("a manifest-less rail built the wrong dispatch body")
    return bad


def light_rail_repair_problems() -> list[str]:
    """A read-only rail must be repaired inside two hours, or the morning read is blind.

    Measured 2026-12-28: watch-hours' daily 06:17Z fire produced no run at all. Its
    backfill grace was 240 min, so rail-due was not even allowed to dispatch it until
    10:17Z -- one minute after the 07:00 audit read the rail at 10:16Z and turned the
    day RED. Repair and judgment shared one deadline, so the counter could only ever be
    judged blind. The same held for daily-audit (180 min).

    The set is swept, never listed: any rail whose workflow declares a whole job of
    15 minutes or less is a read-and-commit, and its repair must be due more than an
    hour before the evening, i.e. grace <= 120. A builder keeps its own longer grace.
    """
    bad: list[str] = []
    for rail, conf in D.RAILS.items():
        path = os.path.join(ROOT, ".github", "workflows", f"{rail}.yml")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        m = re.search(r"timeout-minutes:\s*(\d+)", src)
        if not m or int(m.group(1)) > 15:
            continue
        if conf["grace"] > 120:
            bad.append(f"{rail} is a {m.group(1)}-min read job with a {conf['grace']}-min "
                       f"repair grace: the morning read judges it before rail-due may act")
    return bad


def main() -> int:
    bad = (cases() + real_cadence_problems() + workflow_problems() + state_problems()
           + aux_run_problems() + backoff_problems() + dispatch_cap_problems()
           + queue_depth_problems() + monitor_backfill_problems()
           + counter_backfill_problems() + manifestless_dispatch_problems()
           + light_rail_repair_problems())
    bad.extend(check_cron_fields())
    for b in bad:
        print(f"FAIL: {b}")
    if bad:
        return 1
    print("OK: rail-due fires on a lost build, stays quiet on time, never stacks a "
          "second build, stops waking a rail that keeps failing, and refuses a deep queue")
    return 0


if __name__ == "__main__":
    sys.exit(main())
