#!/usr/bin/env python3
"""Health of the channel rails -- what is live, what is due, what has gone stale.

Answers one question at a time, with numbers: *is the machine still working?*
A rail that silently stops is the failure this exists to catch. GitHub's own
scheduler never fired for this repo (measured 2026-11-03: `event=schedule` total
0 while every push triggered), so "the cron will run it" is not evidence that
anything ran. Only the last successful run time is.

    python3 scripts/health.py              # print a report, exit 1 if stale
    python3 scripts/health.py --write      # also write docs/HEALTH.md
    python3 scripts/health.py --json       # machine-readable

Stale means: a rail whose last successful run is older than its own interval by a
margin. A rail that has never run is stale, not fine -- silence is the bug.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.environ.get("GITHUB_REPOSITORY", "kongkeat938/ai-content-lab")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or os.environ.get("KONGKEAT_GH_TOKEN")
sys.path.insert(0, HERE)
import publish_batch  # noqa: E402 -- the retry budget, never a second copy of it

BUILDS_PER_WEEK = {"night-compilation": 3}   # Mon/Wed/Fri (its own cron)

CHAIN_TICK_MIN = 120     # watchdog.yml ticks the foreman every 2 h
WORKFLOW_DIR = os.path.join(ROOT, ".github", "workflows")


def backfill_window_days(per_week: int) -> float:
    """One full inter-build gap plus a day of slack."""
    return 7.0 / per_week + 1.0


def longform_expected(per_week: int, workflow: str) -> int:
    """Health threshold for a rail the foreman backfills past a DERIVED window.

    The foreman dispatches such a rail only when its last success is older than
    `backfill_window_days(per_week)`, so the window alone is not a fault -- and a
    rail's own run can take its full `timeout-minutes` before that success is
    recorded. Measured 2026-11-19, every one of these thresholds was the literal
    11520 (8 d) while the night rail's real window is 3.33 d: a night rail dead
    for 6 days still read "fresh", so the report that exists to catch a silence
    could not see one. Derived here so raising a cadence cannot leave it behind.

    Slack is two chain ticks (one for the dispatch latency, one dropped tick --
    the same margin `EXPECTED["foreman"]=240` takes over the 120-min tick) plus
    the rail's own run time.
    """
    window = backfill_window_days(per_week) * 24 * 60
    src = open(os.path.join(WORKFLOW_DIR, workflow + ".yml"), encoding="utf-8").read()
    m = re.search(r"timeout-minutes:\s*(\d+)", src)
    runtime = int(m.group(1)) if m else 0
    return int(window) + 2 * CHAIN_TICK_MIN + runtime


# workflow name -> (how often it should succeed, in minutes)
# Intervals are set against the rail's REAL driver, not its nominal cron. GitHub's
# cron is unreliable here (measured 2026-11-07), so most rails are actually driven
# by the watchdog chain, which ticks the foreman every 2 h -- a threshold below
# that fires on a perfectly healthy chain. Silence is the bug: a rail that has
# never succeeded is stale, not fine. The long-form rails are computed from the
# foreman's own cadence (see `longform_expected`), never typed as a literal.
EXPECTED = {
    # Only rails that still exist and drive themselves. Measured 2026-11-29: 30
    # rails had been retired and this table still watched four of them, so a
    # deleted rail threw FileNotFoundError instead of a report. Measured again
    # 2027-01-02: the dharma/genx rails lost their crons and were disabled, and
    # watching them would have reported a fault every day for a rail K retired.
    "progress": 1700,
    "watch-hours": 2880,  # daily cron (2026-11-30); 2 days tolerates one missed fire
    "counter-ledger": 2880,
    # Every 6 h; it is the only thing that notices a dropped long-form build now
    # that the watchdog/foreman pair is gone (2026-11-29).
    "rail-due": 720,
    # PCSEV is the only channel (K, 2027-01-02), so these are the rails whose
    # silence means the lane stopped: the daily build (02:17Z + 08:23Z), the drain
    # that publishes a deferred artifact (8 fires), the hourly view counter and the
    # daily Short. Each threshold is two of its own cron periods.
    "pcsev-af": 2880,
    "pcsev-drain": 480,
    "pcsev-hourly": 240,
    "pcsev-short-af": 2880,
    "analytics": 2880,
    "ai-label": 2880,
}

# A paused channel (content/PAUSED) stops its own rails on purpose, so those rails
# go quiet and must not read as a fault -- a paused rail reported as "never
# succeeded" is the same class of false alarm this file keeps learning about. The
# short-pool check for the channel is suppressed the same way.
# kongkeat's own rails were retired with the pause, so nothing is mapped today.
# The mechanism stays: a paused channel that does have a dedicated rail must be
# listed here, or health reports its silence as a fault.
PAUSED_RAILS: dict[str, list[str]] = {}


def paused_channels() -> set:
    p = os.path.join(ROOT, "content", "PAUSED")
    if not os.path.exists(p):
        return set()
    with open(p, encoding="utf-8") as fh:
        return {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}


def paused_rail_names(paused: set) -> set:
    return {r for ch in paused for r in PAUSED_RAILS.get(ch, [])}


def gh(path: str) -> dict:
    req = urllib.request.Request(f"https://api.github.com{path}",
                                 headers={"Authorization": f"token {TOKEN}",
                                          "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as fh:
        return json.load(fh)


def load(rel: str, default):
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return default
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def last_runs() -> dict:
    """The newest run of each watched workflow, and its newest *successful* run.

    Read per workflow, not from one repo-wide page. A single
    `/actions/runs?per_page=60` page holds only the most recent ~60 runs across
    every workflow; on a busy day `pages build and deployment` alone fills it, so
    a slow rail's last success slides out of the window and is reported STALE
    although it ran (measured 2026-11-04: grow-shorts-pool succeeded 01:59Z but
    the 60-run page only reached back to 04:30Z). Querying the workflow's own
    endpoint makes the window the workflow's, not the repo's.

    The endpoint is addressed by numeric workflow id, resolved from the workflow
    list. Addressing by file name breaks on any rail whose display name differs
    from its file name ("fetch music" vs fetch-music.yml) -- the 404 used to blank
    the whole report via the `_error` path (fixed 2026-11-09).
    """
    try:
        wfs = gh(f"/repos/{REPO}/actions/workflows?per_page=100").get("workflows", [])
    except Exception as exc:  # network, auth, rate limit
        return {"_error": str(exc)[:120]}
    by_name = {w["name"]: w["id"] for w in wfs}
    out: dict = {}
    for name in EXPECTED:
        wid = by_name.get(name)
        if wid is None:
            continue
        try:
            runs = gh(f"/repos/{REPO}/actions/workflows/{wid}/runs?per_page=30")
        except Exception:  # one unreadable rail must not blank the whole report
            continue
        items = runs.get("workflow_runs", [])
        if not items:
            # A workflow that has runs cannot return an empty list; a transient
            # empty page (proxy blip, rate limit) does. Retry once, and if it is
            # still empty mark it UNREADABLE -- never "never succeeded", which
            # would cry wolf on a rail that is fine (measured 2026-11-12:
            # set-thumbnails read as "never succeeded" while it had 29 successes).
            for _ in range(2):
                time.sleep(1.0)
                try:
                    items = gh(f"/repos/{REPO}/actions/workflows/{wid}/runs?per_page=30"
                               ).get("workflow_runs", [])
                except Exception:
                    items = []
                if items:
                    break
            if not items:
                out[name] = {"unreadable": True}
                continue
        last = items[0]
        success = next((r for r in items if r["conclusion"] == "success"), None)
        sched = next((r for r in items if is_clock(r)), None)
        out[name] = {"last": last["created_at"], "last_status": last["conclusion"],
                     "last_success": success["created_at"] if success else None,
                     "last_scheduled": sched["created_at"] if sched else None}
    return out


def is_clock(run: dict) -> bool:
    """A run something other than a person asked for: the rail's cron, or a dispatch.

    A human dispatch is not a clock (measured 2026-11-29: a hand-dispatched success
    kept a dead cron green). An automated dispatch is: rail-due's own cron has never
    fired in this repo (measured 2026-12-14), yet publish-batch, publish-shorts and
    night-compilation dispatch it every hour -- so a schedule-only rule reported
    STALE for ever and would have hidden a real silence behind that noise.
    """
    event = run.get("event")
    if event == "schedule":
        return True
    if event != "workflow_dispatch":
        return False
    actor = ((run.get("actor") or {}).get("login")
             or (run.get("triggering_actor") or {}).get("login") or "")
    return actor.endswith("[bot]")


def has_cron(workflow: str) -> bool:
    """Does this rail still own a `cron:` trigger? Then its own clock is the driver."""
    path = os.path.join(WORKFLOW_DIR, workflow + ".yml")
    if not os.path.exists(path):
        return False
    with open(path, encoding="utf-8") as fh:
        return re.search(r"^\s*- cron:", fh.read(), re.M) is not None


def age_min(iso: str | None) -> float | None:
    if not iso:
        return None
    when = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - when).total_seconds() / 60


ALERT_TITLE = "rail health: an automation has gone quiet"


def upsert_alert(stale: list, generated: str) -> None:
    """Open an issue when a rail goes quiet, and close it when all are fresh.

    Writing docs/HEALTH.md is not enough: the foreman runs health with `|| true`,
    so a STALE section sat in a file nobody opened. The alert has to arrive where
    it will be seen -- a GitHub issue -- and it must clear itself, or the channel
    is trained to ignore it.
    """
    repo = os.environ.get("GITHUB_REPOSITORY", REPO)
    try:
        listed = subprocess.run(["gh", "issue", "list", "--repo", repo, "--state", "open",
                                 "--search", ALERT_TITLE, "--json", "number,title"],
                                capture_output=True, text=True, check=True)
        existing = next((i for i in json.loads(listed.stdout or "[]")
                         if i["title"] == ALERT_TITLE), None)
        if stale:
            body = "\n".join(
                [f"Measured {generated}. These automations are not behaving:", ""]
                + [f"- {s}" for s in stale] + ["",
                   "_Opened/updated by scripts/health.py; it closes itself when every rail is fresh._"])
            if existing:
                subprocess.run(["gh", "issue", "comment", str(existing["number"]),
                                "--repo", repo, "--body", body], check=True)
                print(f"alert updated on issue #{existing['number']}")
            else:
                subprocess.run(["gh", "issue", "create", "--repo", repo,
                                "--title", ALERT_TITLE, "--body", body], check=True)
                print("alert issue opened")
        elif existing:
            subprocess.run(["gh", "issue", "comment", str(existing["number"]), "--repo", repo,
                            "--body", f"All rails fresh again as of {generated}. Closing."], check=True)
            subprocess.run(["gh", "issue", "close", str(existing["number"]),
                            "--repo", repo], check=True)
            print(f"alert cleared; closed issue #{existing['number']}")
    except Exception as exc:  # a report must never fail the rail
        print(f"alert step skipped: {exc}")


# A terminal entry already has a decision; counting it as "due" made health say a
# 120-min build was owed even though its rebuilt 90-min twin (`_r2`) was live.
TERMINAL_LONG = ("abandoned", "superseded", "retired", "blocked", "missing_source")


def long_due(v: dict, now: datetime | None = None) -> bool:
    """True only when this long-form still needs a publish attempt."""
    if v.get("video_id") or v.get("state") in TERMINAL_LONG:
        return False
    # A hold that used every retry is not due: the rail refuses it, so a DUE here
    # would be a false alarm every hour until someone renders a replacement.
    if int(v.get("held_attempts") or 0) >= publish_batch.HELD_MAX_ATTEMPTS:
        return False
    now = now or datetime.now(timezone.utc)
    nb = v.get("not_before")
    if nb and datetime.fromisoformat(nb.replace("Z", "+00:00")) > now:
        return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--alert", action="store_true",
                    help="open/update (or clear) the health issue from the stale list")
    args = ap.parse_args()

    runs = last_runs()
    pub = load("content/ch2_publish.json", {"videos": []})
    thumbs = load("content/ch2_thumbnails.json", {"thumbnails": {}})
    limits = load("content/upload_limit.json", {}).get("channels", {})

    # Shorts now run on more than one channel; report each, not just ch2.
    SHORTS = {
        "dharma": ("content/ch2_shorts.json", "content/ch2_shorts/scripts.json",
                   "UCM3QO5L_pmj34n1JVlbhh-w"),
        "genx": ("content/ch1_shorts.json", "content/ch1_shorts/scripts.json",
                 "UCI6EfsgM1HNjrYarvigxyrQ"),
    }

    due_long = [v["key"] for v in pub["videos"] if long_due(v)]
    held_long = [v["key"] for v in pub["videos"]
                 if not v.get("video_id") and v.get("state") not in TERMINAL_LONG
                 and v.get("not_before")
                 and datetime.fromisoformat(v["not_before"].replace("Z", "+00:00")) > datetime.now(timezone.utc)]
    live_long = [v["key"] for v in pub["videos"] if v.get("video_id")]

    shorts: dict = {}
    for slug, (man_rel, pool_rel, cid) in SHORTS.items():
        man = load(man_rel, {"shorts": {}})
        pool = load(pool_rel, [])
        rec = limits.get(cid, {})
        capped = bool(rec.get("reset_at")) and datetime.fromisoformat(
            rec["reset_at"].replace("Z", "+00:00")) > datetime.now(timezone.utc)
        shorts[slug] = {"live": len(man["shorts"]), "pool": len(pool),
                        "waiting": len([s for s in pool if s["id"] not in man["shorts"]]),
                        "capped_until": rec.get("reset_at") if capped else None}

    stale = []
    unreadable = []
    paused_rails = paused_rail_names(paused_channels())
    blind = "_error" in runs
    if not blind:
        for name, every in EXPECTED.items():
            e = runs.get(name)
            if name in paused_rails:
                # Its channel is paused on purpose (content/PAUSED), so this rail
                # SHOULD be quiet. Do not report it as stale or unreadable.
                continue
            if e and e.get("unreadable"):
                # A transient empty read is not a dead rail; flag it as a gap,
                # not a fault, so the alert does not cry wolf.
                unreadable.append(name)
                continue
            # publish-batch only has work when a long video is due; a long quiet
            # gap between long videos is the plan, not a fault.
            if name == "publish-batch" and not due_long:
                continue
            if not e or not e.get("last_success"):
                stale.append(f"{name}: never succeeded")
                continue
            a = age_min(e["last_success"])
            if a is not None and a > every:
                stale.append(f"{name}: last success {a/60:.1f} h ago (expected <= {every/60:.1f} h)")
            # A manual dispatch is not the clock. Measured 2026-11-29: night-compilation's
            # cron stopped firing after 2026-11-20 and three Mon/Wed/Fri builds were
            # skipped, while a hand-dispatched success on 11-28 kept this report green.
            if has_cron(name):
                s = age_min(e.get("last_scheduled"))
                if s is None:
                    stale.append(f"{name}: no clock has fired -- neither the cron nor an "
                                 f"automated dispatch, so nothing produces this on its own")
                elif s > every:
                    stale.append(f"{name}: clock last fired {s/60:.1f} h ago "
                                 f"(expected <= {every/60:.1f} h); a human dispatch does not count")
        for slug, s in shorts.items():
            if s["waiting"] == 0 and not s["capped_until"]:
                stale.append(f"{slug}: pool empty and not capped -- the rail has nothing to ship")

    report = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runs": runs,
        "live_long": live_long,
        "due_long": due_long,
        "held_long": held_long,
        "shorts": shorts,
        "thumbnails_queued": len(thumbs["thumbnails"]),
        "stale": stale,
        "unreadable": unreadable,
        "blind": blind,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1 if (stale or blind) else 0

    lines = [f"# Channel health — {report['generated']}", ""]
    lines.append(f"- long videos live: **{len(live_long)}** {live_long}")
    if due_long:
        lines.append(f"- long videos DUE now: {due_long}")
    if held_long:
        lines.append(f"- long videos held for cadence: {held_long}")
    lines.append(f"- thumbnails queued: {len(thumbs['thumbnails'])}")
    lines.append("")
    lines.append("## shorts")
    for slug, s in shorts.items():
        cap = f", capped until {s['capped_until']}" if s["capped_until"] else ""
        lines.append(f"- {slug}: {s['live']} live of {s['pool']} in the pool "
                     f"({s['waiting']} waiting{cap})")
    lines.append("")
    lines.append("## rails")
    if "_error" in runs:
        lines.append(f"- could not read runs: {runs['_error']}")
    else:
        for name in sorted(EXPECTED):
            e = runs.get(name)
            if name in paused_rails:
                lines.append(f"- {name}: paused (content/PAUSED) — quiet on purpose")
                continue
            if not e:
                lines.append(f"- {name}: **never ran**")
                continue
            if e.get("unreadable"):
                lines.append(f"- {name}: run history unreadable this pass (transient; "
                             "not counted as stale)")
                continue
            a = age_min(e.get("last_success"))
            last = age_min(e["last"])
            lines.append(f"- {name}: last {e['last_status']} {last:.0f} min ago; "
                         f"last success {'never' if a is None else f'{a/60:.1f} h ago'}")
    lines.append("")
    if blind:
        lines.append("## rails UNKNOWN — could not read run history")
        lines.append("- this is a blind report, not a fresh one: the run history could not "
                     "be read, so no rail's freshness is known")
    elif stale:
        lines.append("## STALE")
        lines += [f"- {s}" for s in stale]
    elif unreadable:
        lines.append("## all rails fresh (some run history unreadable this pass)")
        lines += [f"- {n}: transient read gap, not stale" for n in unreadable]
    else:
        lines.append("## all rails fresh")

    text = "\n".join(lines) + "\n"
    print(text)
    if args.write:
        with open(os.path.join(ROOT, "docs", "HEALTH.md"), "w", encoding="utf-8") as fh:
            fh.write(text)
    if args.alert and not blind:
        # Never clear an alert on a blind read: "could not read" is not "all fresh",
        # and closing the issue here would silence a real alert during an outage.
        upsert_alert(stale, report["generated"])
    return 1 if (stale or blind) else 0


if __name__ == "__main__":
    sys.exit(main())
