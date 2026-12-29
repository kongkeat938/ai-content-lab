#!/usr/bin/env python3
"""Keep the long-form engine fed when GitHub's clock drops a build.

Measured 2026-11-29: `night-compilation` is the only rail that makes long-form
video, it is driven by its own Mon/Wed/Fri cron, and that cron stopped firing
after 2026-11-20 -- three scheduled builds were skipped while a hand-dispatched
run on 11-28 kept `health.py` green. The dispatcher pair (watchdog + foreman)
that used to backfill was retired on 2026-11-29, so nothing noticed.

This is the smallest thing that notices: every 6 h it reads the rail's own run
history and dispatches one build if the last success is older than a cadence
window. It does nothing when a build is already running or queued, so it cannot
pile runs up, and it does nothing while the rail is on time.

    python3 scripts/longform_due.py                # report only
    python3 scripts/longform_due.py --dispatch     # dispatch if due (the rail does this)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "kongkeat938/ai-content-lab")
TOKEN = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
         or os.environ.get("KONGKEAT_GH_TOKEN"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
# Every rail whose GitHub cron has dropped a fire without a trace. `grace` is how
# long a fire may go without producing a run before it counts as lost: generous on
# the heavy builds, because a late cron that still fires would double a 4K render,
# and tight on Shorts, where a missed slot is simply a lost upload and the channel
# cap bounds any duplicate.
# How many release slots may already be queued before a build is refused. Measured
# 2026-12-27: two dharma builds a day against one release a day pushed the queue to
# 2027-01-06 (10 days), each build costing ~5 h of runner for a video that waits.
QUEUE_MAX_DAYS = 7
RAILS = {
    "night-compilation": {"grace": 240, "inputs": {}, "manifest": "content/ch2_publish.json"},
    "genx-longform": {"grace": 240, "inputs": {}, "manifest": "content/ch1_publish.json"},
    "publish-shorts": {"grace": 120, "inputs": {"per_run": "1"}},
    # The only rail that can put a finished long-form on a channel. Measured
    # 2026-12-02: it was dharma-only for weeks and nothing noticed; a lost fire
    # here leaves a "ready" entry sitting forever, so it gets the same calendar
    # check as the builders. `slot` keeps the cadence when it backfills.
    "publish-batch": {"grace": 240, "inputs": {"publish_at": "slot"}},
    # AF's own Shorts rail. PCSEV is AF's channel (content/OWNERS.json), so the agent's
    # publish-shorts matrix may not carry it -- this is the only rail that puts a Short there.
    # It was dispatch-only until 2026-12-24 and a finished clip waited nine days for a human to
    # name it; `file: next` lets the rail find the oldest unpublished clip itself, and exit 3
    # ("nothing waiting") is a wait, not a miss.
    "pcsev-short-af": {"grace": 240, "inputs": {"file": "next"}},
    # K's 07:00 sweep (2026-12-27). It writes one issue instead of staying silent, so a lost
    # fire is visible; the grace covers a busy morning on a shared runner. Capped at two
    # hours with watch-hours: the run is a 15-min read-and-commit, and a repair that is not
    # due until after the morning read has already judged it is a blind morning.
    "daily-audit": {"grace": 120, "inputs": {}},
    # The 07:00 command set (K 2026-12-28): audit -> dispatch -> queue gate, as one entry point.
    # It runs the audit that daily-audit also runs, so the two can be backfilled independently;
    # re-running is idempotent (the issue is updated by title, a running rail is never doubled).
    "morning-run": {"grace": 240, "inputs": {}},
    # The rail that measures reach (YPP hours/subs). Its 08:30Z fire was missed on 2026-12-27
    # and nothing noticed -- rail-due only watched the builders, so the ledger was left 26.9 h
    # old. Registered here so a dropped fire is backfilled like any other rail's.
    "analytics": {"grace": 120, "inputs": {}},
    # The daily 4K build on PCSEV, the channel AF is actively publishing to. Its
    # cron dropped every fire on 2026-12-13 (all runs that day were manual
    # dispatches), and a missed fire leaves the channel silent, so it gets the
    # same calendar check as the other builders. publish=true: a build that never
    # uploads earns no watch-hour.
    "pcsev-af": {"grace": 240, "inputs": {"publish": "true"}},
    # The YPP measurement itself. Its daily 06:17 fire is dropped like every other
    # cron in this repo, and a lost fire is a missing day in the only series the
    # business is judged by. Cheap (~1 min) and a duplicate sample in one day is
    # harmless (the history keeps the last 53), so it is repaired inside the hour:
    # measured 2026-12-28, the 06:17Z fire produced no run, and with a 240-min grace
    # the repair was not even due until 10:17Z -- one minute AFTER the 07:00 audit
    # read the rail (10:16Z) and called the day RED. A repair deadline that lands
    # after the read can only ever produce a blind morning.
    "watch-hours": {"grace": 120, "inputs": {}},
    # The disclosure backfill: 381 clips without the flag at 50 units each, so it needs
    # ~4 nightly runs. A dropped fire is a lost night of the debt, and the label job is
    # the only thing that pays it -- measured 2026-12-22, its 08:05 fire is as droppable
    # as every other cron here.
    "ai-label": {"grace": 120, "inputs": {"apply": "true", "limit": "120"}},
    # The only rail that can turn a finished ch4 render into a watch-hour. Measured
    # 2026-12-24: the 05:45Z fire produced no run, and the quota window is narrow -- the
    # shared Data API quota is fresh from 08:00Z (00:00 Pacific) and the ch1/ch2 publish
    # crons start spending it at 09:30Z. A dropped fire there costs a whole day, so
    # rail-due re-dispatches it like every other builder. The drain is idempotent: it
    # publishes at most one row (cadence) and says so when nothing is waiting.
    "pcsev-drain": {"grace": 120, "inputs": {}},
    # The hourly view-count series (`content/af_shorts/hourly.jsonl`) -- the only live
    # measure of what a Short earns after the RSS lag. Measured 2026-12-28: it was watched
    # by the 07:00 audit but absent from this table, so four fires (00:07/01:07/02:07/03:07Z)
    # dropped unbackfilled and the series sat 5 h with 11 lines/day instead of 24. Hourly
    # cron self-heals after one lost fire, so the grace covers two before it re-dispatches;
    # the job is a read plus a commit, ~1 min, and it refuses to upload anything.
    "pcsev-hourly": {"grace": 90, "inputs": {}},
    # The cover re-cut budget (`thumbnails.set` = 50 quota units each, ledger
    # `content/short_covers_recut.json`). A lost night is a lost slice of the 331-cover debt,
    # so it gets backfilled -- but at half the nightly budget, because a backfill can land
    # outside the 21:20Z slot and a 100-cover run at 08:20Z once spent the day's quota before
    # the channel posted anything (measured 2026-12-23).
    "covers-daily": {"grace": 120, "inputs": {"budget": "5"}},
    # The North Star measurement itself was in NO roster: measured 2026-12-29, its 04:43Z
    # fire produced no run (last run 2026-12-28 13:39Z) and nothing went red, so the
    # 4,000-hour number could stand still for a day unnoticed. The job is a read plus a
    # commit (~2 min, Analytics quota), it never renders or uploads, and its own append is
    # idempotent -- so a backfill is always safe.
    "counter-ledger": {"grace": 120, "inputs": {}},
}
TARGET = "night-compilation"
WORKFLOW = os.path.join(WORKFLOWS, f"{TARGET}.yml")
# Fallback only: used when the workflow's cron cannot be read. The real rule is
# the calendar -- a build is due when a scheduled fire came and went without one.
WINDOW_H = 84.0
# A fire that produces no run within this long is treated as lost. Covers cron
# lateness plus queue time; a build that started is `running`, so it cannot be
# dispatched twice.
GRACE_MIN = 90


def _field(spec: str, lo: int, hi: int) -> set[int]:
    """One cron field as the set of values it fires on.

    Covers "*", "1-5", "1,3,5" and step values ("*/3", "1-20/6"). Measured
    2026-12-02: publish-batch runs `17 */3 * * *`, and the parser crashed on it with
    `ValueError: invalid literal for int() with base 10: '*/3'` -- the watcher died
    on the last rail of its own list, every hour.
    """
    out: set[int] = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, step_s = part.split("/", 1)
            step = int(step_s)
        if part == "*":
            values = list(range(lo, hi + 1))
        elif "-" in part:
            a, b = part.split("-", 1)
            values = list(range(int(a), int(b) + 1))
        else:
            values = [int(part)]
        out |= set(values[::step])
    return out


def crons(path: str = WORKFLOW) -> list[tuple[set[int], set[int], set[int]]]:
    """(days of week, hours, minutes) for every `- cron:` line in the workflow.

    Read from the rail itself, so changing the cadence cannot leave a stale
    window behind: measured 2026-12-02, the rail went to Mon-Fri and a fixed
    84-hour window would only have noticed a lost weekday build two days later.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return []
    out = []
    for m in re.finditer(r'-\s*cron:\s*"([^"]+)"', text):
        parts = m.group(1).split()
        if len(parts) != 5:
            continue
        minute, hour, _dom, _mon, dow = parts
        if dow == "*":
            days = set(range(7))
        elif dow == "7":
            days = {0}
        else:
            days = {d % 7 for d in _field(dow, 0, 7)}
        out.append((days, _field(hour, 0, 23), _field(minute, 0, 59)))
    return out


def next_fire(after: datetime, table: list[tuple[set[int], set[int], set[int]]]
              ) -> datetime | None:
    """The first scheduled fire strictly after `after` (UTC), or None."""
    if not table:
        return None
    start = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for step in range(0, 8 * 24 * 60):
        t = start + timedelta(minutes=step)
        for days, hours, minutes in table:
            if t.isoweekday() % 7 in days and t.hour in hours and t.minute in minutes:
                return t
    return None


def queue_depth(manifest: dict, now: datetime) -> tuple[int, str]:
    """How many future release slots the manifest already holds, and the last one.

    A queued release is a finished video waiting for its 19:30 slot. Building more
    while the queue is deep spends a 4-5 h render on a video that cannot go out for
    days, and the content goes stale in the meantime.
    """
    slots = []
    for v in (manifest or {}).get("videos", []):
        if not isinstance(v, dict) or v.get("state") == "withdrawn":
            continue
        stamp = v.get("publish_at")
        if not stamp:
            continue
        try:
            when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        if when > now:
            slots.append(when)
    if not slots:
        return 0, ""
    return len(slots), max(slots).strftime("%Y-%m-%d")


def should_dispatch(last_success: datetime | None, now: datetime,
                    running: bool, table: list | None = None,
                    window_h: float = WINDOW_H, grace_min: float = GRACE_MIN
                    ) -> tuple[bool, str]:
    if running:
        return False, "a build is already running or queued"
    if last_success is None:
        return True, "no successful build on record"
    nxt = next_fire(last_success, table if table is not None else crons())
    if nxt is not None:
        if now > nxt + timedelta(minutes=grace_min):
            return True, (f"the fire at {nxt:%Y-%m-%d %H:%M}Z produced no build "
                          f"({grace_min:.0f} min grace)")
        return False, f"next fire {nxt:%Y-%m-%d %H:%M}Z is not due yet"
    age_h = (now - last_success).total_seconds() / 3600
    if age_h > window_h:
        return True, f"last success {age_h:.1f} h ago (window {window_h:.0f} h)"
    return False, f"last success {age_h:.1f} h ago, inside the {window_h:.0f} h window"


def _load_manifest(rel: str) -> dict:
    if not rel:
        return {}
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _gh(path: str) -> dict:
    req = urllib.request.Request(f"https://api.github.com{path}",
                                 headers={"Authorization": f"token {TOKEN}",
                                          "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as fh:
        return json.load(fh)


def _gh_post(path: str) -> dict:
    req = urllib.request.Request(f"https://api.github.com{path}", data=b"{}", method="POST",
                                 headers={"Authorization": f"token {TOKEN}",
                                          "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as fh:
        body = fh.read()
    return json.loads(body or b"{}")


def _workflow_id(target: str = TARGET) -> int:
    for w in _gh(f"/repos/{REPO}/actions/workflows?per_page=100").get("workflows", []):
        if w.get("name") == target:
            return int(w["id"])
    raise SystemExit(f"{target} is not a workflow in {REPO}")


def run_timeout_minutes(path: str) -> int:
    """The longest `timeout-minutes:` in a workflow, or a generous default."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return 360
    vals = [int(m) for m in re.findall(r"timeout-minutes:\s*(\d+)", text)]
    return max(vals) if vals else 360


def stale_runs(active: list[dict], timeout_min: int, now: datetime,
               buffer_min: int = 20) -> list[tuple[dict, float]]:
    """Runs still `in_progress` past their own timeout: GitHub should have killed them.

    Measured 2026-12-13: genx-longform (timeout 330 min) sat `in_progress` for 10 h
    and the rail was silently stalled -- `cancel-in-progress: false` means the zombie
    holds the concurrency group and every later dispatch queues behind it, while
    rail-due sees "a build is running" and dispatches nothing. Nothing reaps it.
    """
    out = []
    for run in active:
        if run.get("status") != "in_progress":
            continue
        try:
            started = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        age_min = (now - started).total_seconds() / 60
        if age_min > timeout_min + buffer_min:
            out.append((run, age_min))
    return out


def _cadence_runs(runs: list[dict]) -> list[dict]:
    """Runs that count toward a rail's cadence. A workflow can do side work (pcsev-af's
    "aux: covers" run rebuilds thumbnails without building or publishing); letting that
    satisfy the calendar hid a dropped daily build on 2026-12-15."""
    return [r for r in runs if not str(r.get("display_title") or "").startswith("aux:")]


BACKOFF_MIN = 45.0
# A rail that keeps being re-dispatched burns runners and the day's quota. Measured
# 2026-12-22: publish-shorts and motion-rail ran every ~2 minutes for 25 minutes
# (22:34-22:59Z), each run dying on the same exhausted quota. Nothing counted how
# often a rail had been woken, so the loop could not end itself.
MAX_DISPATCHES_PER_HOUR = 3


def dispatches_in_window(runs: list[dict], now: datetime, minutes: float = 60.0) -> int:
    """How many runs of a rail were created in the last `minutes`."""
    n = 0
    for r in runs:
        try:
            when = datetime.fromisoformat(str(r.get("created_at")).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        if 0 <= (now - when).total_seconds() <= minutes * 60:
            n += 1
    return n


def recent_failure_age(runs: list[dict], now: datetime,
                       minutes: float = BACKOFF_MIN) -> float | None:
    """Age in minutes of the newest completed run when it FAILED, else None.

    Measured 2026-12-19: pcsev-af failed four times in seven minutes ("no mural
    story queued") because a rail whose last run failed is still "due", so rail-due
    re-dispatched it on every tick. A broken rail must stay red, not spin.
    """
    done = [r for r in _cadence_runs(runs) if r.get("status") == "completed"]
    if not done:
        return None
    newest = max(done, key=lambda r: r.get("created_at") or "")
    if newest.get("conclusion") not in ("failure", "timed_out"):
        return None
    stamp = newest.get("updated_at") or newest.get("created_at")
    try:
        when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    age = (now - when).total_seconds() / 60
    return age if 0 <= age < minutes else None


def _recent_failure(wid: int) -> float | None:
    runs = _gh(f"/repos/{REPO}/actions/workflows/{wid}/runs?per_page=5").get("workflow_runs", [])
    return recent_failure_age(runs, datetime.now(timezone.utc))


def _state(wid: int) -> tuple[datetime | None, bool]:
    runs = _cadence_runs(
        _gh(f"/repos/{REPO}/actions/workflows/{wid}/runs?per_page=20").get("workflow_runs", []))
    # Any status other than "completed" occupies the rail: GitHub reports a run
    # waiting on a concurrency group as "pending" (not "queued"), and a dispatch
    # while one is pending cancels it -- measured 2026-12-13, rail-due dispatched
    # publish-shorts three times in two minutes and every new run superseded the
    # last pending one, so no upload started.
    running = any(r.get("status") != "completed" for r in runs)
    last = next((r for r in runs if r.get("conclusion") == "success"), None)
    when = (datetime.fromisoformat(last["created_at"].replace("Z", "+00:00"))
            if last else None)
    return when, running


def check(target: str, dispatch: bool) -> int:
    conf = RAILS.get(target, {"grace": GRACE_MIN, "inputs": {}})
    table = crons(os.path.join(WORKFLOWS, f"{target}.yml"))
    if not table:
        # A rail with no schedule has nothing to backfill, and treating it as
        # overdue would dispatch it every hour.
        print(f"{target}: skip -- no cron in the workflow")
        return 0
    wid = _workflow_id(target)
    last, running = _state(wid)
    active = _cadence_runs([r for r in _gh(f"/repos/{REPO}/actions/workflows/{wid}/runs?per_page=20")
                            .get("workflow_runs", []) if r.get("status") != "completed"])
    zombies = stale_runs(active, run_timeout_minutes(os.path.join(WORKFLOWS, f"{target}.yml")),
                         datetime.now(timezone.utc))
    for run, age_min in zombies:
        if dispatch:
            _gh_post(f"/repos/{REPO}/actions/runs/{run['id']}/cancel")
            print(f"{target}: cancelled stale run {run['id']} ({age_min / 60:.1f} h, past its timeout)")
        else:
            print(f"{target}: STALE run {run['id']} ({age_min / 60:.1f} h, past its timeout) -- would cancel")
    if zombies:
        running = False
    due, why = should_dispatch(last, datetime.now(timezone.utc), running, table,
                               grace_min=conf["grace"])
    print(f"{target}: {'DUE' if due else 'ok'} -- {why}")
    if not (due and dispatch):
        return 0
    runs = _cadence_runs(
        _gh(f"/repos/{REPO}/actions/workflows/{wid}/runs?per_page=50").get("workflow_runs", []))
    woke = dispatches_in_window(runs, datetime.now(timezone.utc))
    if woke >= MAX_DISPATCHES_PER_HOUR:
        print(f"{target}: DUE but already woken {woke} times in the last hour -- "
              f"refusing to spin (cap {MAX_DISPATCHES_PER_HOUR})")
        return 0
    age = _recent_failure(wid)
    if age is not None:
        print(f"{target}: DUE but its last run failed {age:.0f} min ago -- backing off "
              f"{BACKOFF_MIN:.0f} min instead of re-dispatching a broken rail")
        return 0
    depth, last_slot = queue_depth(_load_manifest(conf.get("manifest", "")),
                                   datetime.now(timezone.utc))
    if depth >= QUEUE_MAX_DAYS:
        print(f"{target}: DUE but the queue already holds {depth} releases through "
              f"{last_slot} -- not spending a render on a video that waits")
        return 0
    body = json.dumps({"ref": "main", "inputs": conf["inputs"]}).encode()
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/actions/workflows/{wid}/dispatches",
        data=body, method="POST",
        headers={"Authorization": f"token {TOKEN}",
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30):
        print(f"dispatched one {target} run")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dispatch", action="store_true",
                    help="dispatch a run when a rail is due (default: report only)")
    ap.add_argument("--rail", action="append", default=None,
                    help="rail to check (repeatable; default: every rail in RAILS)")
    args = ap.parse_args()

    if not TOKEN:
        print("no GitHub token: cannot read the rails")
        return 2
    rc = 0
    for target in (args.rail or list(RAILS)):
        try:
            rc |= check(target, args.dispatch)
        except SystemExit as exc:          # unknown workflow name
            print(exc)
            rc = 2
    return rc


if __name__ == "__main__":
    sys.exit(main())
