#!/usr/bin/env python3
"""Wake the agent every hour with the state already measured, so it spends its time fixing
rather than looking.

K, 2026-12-03: "ทำให้สมองตื่นทุก 1 ชั่วโมง เพื่อเอามาแก้ความตาย ความเงียบ หรือความอะไร
ต่างๆนานาที่จะเกิดขึ้นโดยที่เราไม่คาดคิด".

The rails already wake themselves every two minutes; what was missing was something that
notices when they cannot. This runs the deterministic checks first -- heartbeat, orphaned
clips, empty builds -- and hands the result to an agent conversation. If the snapshot is
clean the agent is told to say ALL GREEN and stop, so an uneventful hour costs one short
conversation instead of an investigation.

A wake that cannot happen must be loud: without an API key the script opens an issue
rather than passing quietly.

    python3 scripts/brain_wake.py --dry-run          # print the prompt, call nothing
    python3 scripts/brain_wake.py                    # wake, and record it
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_ready_publisher as ORPHAN  # noqa: E402

LEDGER = os.path.join(ROOT, "content", "brain_wakes.jsonl")
API = os.environ.get("OPENHANDS_BASE_URL", "https://app.all-hands.dev")


def heartbeat_state() -> dict:
    """What heartbeat already knows, without re-deriving it."""
    out = os.path.join("/tmp", "brain_wake_hb.json")
    try:
        os.remove(out)
    except OSError:
        pass
    proc = subprocess.run([sys.executable, os.path.join(HERE, "heartbeat.py"), "--json", out],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, cwd=ROOT)
    try:
        return json.load(open(out, encoding="utf-8"))
    except (OSError, ValueError):
        if proc.returncode == 2:
            said = (proc.stdout or proc.stderr or "").strip().splitlines()
            return {"error": "BLIND: heartbeat cannot measure (%s) -- we are blind, not the pipeline; "
                             "re-run with GITHUB_TOKEN set in the command"
                             % (said[-1] if said else "exit 2")}
        return {"error": "heartbeat produced no report -- treat the pipeline as blind"}


def orphan_state() -> list[dict]:
    manifests = ORPHAN.load()
    rails = ORPHAN.rail_channels(os.path.join(ROOT, ".github", "workflows"))
    return ORPHAN.find_orphans(manifests, rails, ORPHAN.agent_channels(), ORPHAN.paused())


def business_state(path: str | None = None, days: float = 7.0, floor: float = 0.02,
                   stale_h: float = 36.0) -> dict:
    """The YPP counter: rolling long-form watch-hours must not fall.

    Every rail can be green while the business goes backwards. Measured
    2026-12-15: the rolling 28-day long-form total fell 84.1 h (12-08) -> 76.5 h
    (12-15) while the snapshot said ALL GREEN every hour, because nothing in it
    read an outcome. A counter with an invariant carries the truth itself, so it
    belongs in the snapshot, not only in a report nobody opens.
    """
    path = path or os.path.join(ROOT, "docs", "watch_hours.json")
    try:
        samples = json.load(open(path, encoding="utf-8")).get("samples", [])
    except (OSError, ValueError) as exc:
        return {"error": f"BLIND: cannot read {path} ({exc.__class__.__name__})"}

    def longform(s: dict) -> float:
        return sum(float(c.get("longform_watch_hours") or 0) for c in s.get("channels", {}).values())

    usable = [s for s in samples if s.get("channels") and s.get("measured_at")]
    if not usable:
        return {"error": "BLIND: watch_hours.json holds no sample with channels"}
    usable.sort(key=lambda s: s["measured_at"])
    now = datetime.fromisoformat(usable[-1]["measured_at"])
    latest = longform(usable[-1])
    age_h = (datetime.now(timezone.utc) - now).total_seconds() / 3600
    out = {"longform_hours": round(latest, 1),
           "measured_at": usable[-1]["measured_at"],
           "sample_age_h": round(age_h, 1)}
    if age_h > stale_h:
        out["stale"] = True
    # Baseline = the median of the samples 2..14 days old, not one neighbouring day:
    # measured 2026-12-15, the sample 7 days back read 76.8 h while the one a day later
    # read 84.1 h, so a single-sample baseline called a 9% fall "flat" (-0.3%).
    band = [longform(s) for s in usable
            if 2.0 <= (now - datetime.fromisoformat(s["measured_at"])).total_seconds() / 86400 <= 14.0]
    if band:
        band.sort()
        base = band[len(band) // 2] if len(band) % 2 else (band[len(band) // 2 - 1] + band[len(band) // 2]) / 2
        out["baseline_hours"] = round(base, 1)
        out["baseline_samples"] = len(band)
        out["change_pct"] = round((latest - base) / base * 100, 1) if base else None
        if base and latest < base * (1 - floor):
            out["falling"] = True
    return out


def snapshot() -> dict:
    hb = heartbeat_state()
    asleep = hb.get("asleep") or hb.get("sleeping") or []
    failing = hb.get("failing") or []
    return {
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "rails_asleep": asleep if isinstance(asleep, list) else [asleep],
        "rails_failing": failing if isinstance(failing, list) else [failing],
        "heartbeat_error": hb.get("error"),
        "orphaned_clips": orphan_state(),
        "business": business_state(),
        "channels": sorted(ORPHAN.agent_channels()),
    }


def business_fault(biz: dict) -> str | None:
    """One sentence when the YPP counter is falling, stale or unreadable."""
    if biz.get("error"):
        return f"cannot measure the YPP counter: {biz['error']}"
    if biz.get("stale"):
        return (f"the YPP counter is stale: last sample {biz['sample_age_h']} h old "
                f"({biz['measured_at'][:16]})")
    if biz.get("falling"):
        return (f"long-form watch-hours are falling: {biz['longform_hours']} h in the last "
                f"28 days vs a median {biz['baseline_hours']} h over the previous "
                f"{biz.get('baseline_samples', 0)} samples ({biz['change_pct']}%) -- "
                f"reach, not supply, is the constraint")
    return None


FAULT_KINDS = (
    ("long-form watch-hours are falling", "long-form watch-hours falling"),
    ("the YPP counter is stale", "the YPP counter is stale"),
    ("the YPP counter is BLIND", "the YPP counter is blind"),
    ("rails are asleep", "a rail is asleep"),
    ("orphaned clips", "orphaned clips"),
    ("heartbeat", "the heartbeat is unreadable"),
)
_DIGITS = re.compile(r"[0-9][0-9.,%-]*")


def alert_title(fault: str) -> str:
    """One open issue per kind of fault (2026-12-28).

    The title used to be the fault text itself, numbers included, and a number changes every run:
    #518 said -10.1%, #520 said -1x%, #521 said -10.6% -- three open issues for one condition in
    24 hours, each invisible to the others' dedupe. The number belongs in the body; the title
    carries only the kind, so `existing_issue()` can find it.
    """
    fault = (fault or "").strip()
    for prefix, kind in FAULT_KINDS:
        if fault.lower().startswith(prefix.lower()):
            return f"brain-wake: {kind}"
    return ("brain-wake: " + _DIGITS.sub("", fault)).strip()[:70]


def build_prompt(snap: dict) -> str:
    clean = (not snap["rails_asleep"] and not snap.get("rails_failing")
             and not snap["orphaned_clips"] and not snap["heartbeat_error"]
             and not business_fault(snap.get("business") or {}))
    body = json.dumps(snap, ensure_ascii=False, indent=2)
    if clean:
        task = ("The snapshot is clean. Reply 'ALL GREEN' with one sentence and stop. "
                "Do not explore, do not run tools.")
    else:
        faults = [f for f in (snap.get("rails_asleep_fault"), business_fault(snap.get("business") or {}),
                              snap.get("heartbeat_error")) if f]
        fault_text = faults[0] if faults else "something is wrong"
        task = (
            "Something is wrong. Diagnose it with at most 6 tool calls. If the fix is "
            "small and safe (a wrong path, a stale manifest field, a channel filter), "
            "make it, run the relevant test, and commit with scripts/gh_auth.py push. "
            "If it is not small, open ONE issue and stop. Search open issues for that title "
            "first and comment there instead of opening a second one. Use exactly this title, "
            f"which carries no numbers: {alert_title(fault_text)}\n"
            "Put the measured numbers in the body, never in the title -- a title with a number "
            "changes every run, so three duplicate issues were opened for one condition on "
            "2026-12-27/28 (#518/#520/#521). Never publish or upload: the gates decide that.")
    return (
        "You are ak, woken by the hourly brain-wake on kongkeat938/ai-content-lab.\n\n"
        f"State measured one minute ago:\n{body}\n\n{task}\n\n"
        "Hard rules: 4K only, nothing repeated, every rule must be able to REFUSE. "
        "Report in Thai, with numbers.")


CHANNELS = {"ch1": "genx", "ch2": "dharma"}
SILENCE_HOURS = 24.0
LEDGER_SLACK_HOURS = 2.0


def live_last_upload(key: str) -> datetime | None:
    """Newest public upload on the channel, straight from YouTube.

    Measured 2026-12-12: both ledgers were two days stale while the Shorts were live, so a
    ledger-only check called two healthy channels quiet. None means we cannot see it.
    """
    refresh = os.environ.get(f"YT_{key.upper()}_REFRESH_TOKEN")
    client_id, secret = os.environ.get("YT_CLIENT_ID"), os.environ.get("YT_CLIENT_SECRET")
    if not (refresh and client_id and secret):
        return None
    try:
        body = urllib.parse.urlencode({
            "client_id": client_id, "client_secret": secret,
            "refresh_token": refresh, "grant_type": "refresh_token"}).encode()
        with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=body, timeout=30) as r:
            token = json.load(r)["access_token"]
        auth = {"Authorization": f"Bearer {token}"}

        def get(url: str) -> dict:
            return json.load(urllib.request.urlopen(
                urllib.request.Request(url, headers=auth), timeout=30))

        chan = get("https://www.googleapis.com/youtube/v3/channels"
                   "?part=contentDetails&mine=true")["items"][0]
        uploads = chan["contentDetails"]["relatedPlaylists"]["uploads"]
        items = get("https://www.googleapis.com/youtube/v3/playlistItems"
                    f"?part=contentDetails&maxResults=1&playlistId={uploads}").get("items") or []
        stamp = items[0]["contentDetails"]["videoPublishedAt"] if items else None
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None
    except Exception:  # noqa: BLE001 - unreadable live state is "cannot see", not "quiet"
        return None


_FETCHED = False


def fresh_ledger(path: str) -> dict | None:
    """Read the ledger from origin/main, not from the checkout this job started with.

    A keepalive run takes minutes; a publish that lands while it runs is invisible to its
    working tree, and comparing that tree to live YouTube invents a duplicate alarm. Measured
    2026-12-13: Short 214 was committed at 14:54:18 and the 14:54:57 check called the dharma
    ledger "3h stale". Returns None when git cannot answer, so the caller falls back to the file.
    """
    global _FETCHED
    rel = os.path.relpath(os.path.abspath(path), ROOT)
    if rel.startswith(".."):
        return None
    if not _FETCHED:
        _FETCHED = True
        try:
            subprocess.run(["git", "-C", ROOT, "fetch", "--quiet", "origin", "main"],
                           timeout=30, capture_output=True, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        out = subprocess.run(["git", "-C", ROOT, "show", f"origin/main:{rel}"],
                             timeout=20, capture_output=True, text=True, check=True,
                             stdin=subprocess.DEVNULL)
        return json.loads(out.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def channel_silences(hours: float = SILENCE_HOURS, content: str | None = None,
                     live: bool = True) -> list[str]:
    """A rail can run green every hour and publish nothing. Measured 2026-12-05: genx had
    been silent for 37.8 hours while every rail reported success -- cadence and colour both
    said 'fine'. The ledger is the only place that knows whether a clip actually went out."""
    faults = []
    base = content or os.path.join(ROOT, "content")
    now = datetime.now(timezone.utc)
    for key, name in CHANNELS.items():
        path = os.path.join(base, f"{key}_shorts.json")
        data = fresh_ledger(path) if content is None else None
        try:
            if data is None:
                data = json.load(open(path, encoding="utf-8"))
            shorts = data.get("shorts") or {}
        except (OSError, ValueError) as exc:
            faults.append(f"BLIND: cannot read {key} Shorts ledger ({exc})")
            continue
        stamps = []
        for entry in shorts.values():
            try:
                stamps.append(datetime.fromisoformat(
                    str(entry.get("posted_at") or "").replace("Z", "+00:00")))
            except ValueError:
                continue
        if not stamps:
            faults.append(f"BLIND: {name} has no dated Short at all")
            continue
        newest = max(stamps)
        age = (now - newest).total_seconds() / 3600
        seen = live_last_upload(key) if live else None
        if seen:
            live_age = (now - seen).total_seconds() / 3600
            if live_age + LEDGER_SLACK_HOURS < age:
                faults.append(f"{name} ledger is stale: newest entry {age:.0f}h old but YouTube "
                              f"shows an upload {live_age:.0f}h ago -- run scripts/record_short.py "
                              f"or the rails will re-publish a duplicate")
            age = min(age, live_age)
        if age > hours:
            faults.append(f"{name} has not published a Short in {age:.0f}h "
                          f"(limit {hours:.0f}h) -- the rails are green but the channel is quiet")
    return faults


def recent_failures(repo: str, token: str, hours: float = 12) -> list[dict]:
    """A rail is in trouble when its LATEST run is red, not when one run in the window was.

    The first version listed every red run in six hours and buried the live fault under
    runs that had already been fixed and re-run green.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/runs?per_page=100",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            runs = json.load(r).get("workflow_runs") or []
    except Exception:  # noqa: BLE001
        return []
    return latest_failures(runs, cutoff)


def latest_failures(runs: list[dict], cutoff: datetime) -> list[dict]:
    """Pure, so a test can hand it a red rail and watch it refuse to stay quiet."""
    latest: dict = {}
    for run in runs:  # the API returns newest first
        latest.setdefault(run.get("workflow_id"), run)
    out = []
    for run in latest.values():
        if run.get("status") != "completed" or run.get("conclusion") != "failure":
            continue
        try:
            created = datetime.fromisoformat((run.get("created_at") or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        if created >= cutoff:
            out.append({"name": run.get("name"), "at": run.get("created_at"),
                        "url": run.get("html_url")})
    return sorted(out, key=lambda f: f["at"] or "")


def existing_issue(repo: str, token: str, title: str) -> int | None:
    """One open issue per fault, not one every fifteen minutes."""
    q = urllib.parse.quote(f'repo:{repo} is:issue is:open in:title "{title}"')
    req = urllib.request.Request(
        f"https://api.github.com/search/issues?q={q}&per_page=1",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            items = json.load(r).get("items") or []
        return items[0]["number"] if items else None
    except Exception:  # noqa: BLE001 - the issue is a courtesy, not the mechanism
        return None


def open_issue(repo: str, token: str, title: str, body: str) -> bool:
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=json.dumps({"title": title, "body": body}).encode(),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status in (200, 201)
    except Exception as exc:  # noqa: BLE001
        print(f"could not open an issue: {exc}", file=sys.stderr)
        return False


def close_issues(repo: str, token: str, prefix: str) -> list[int]:
    """Close every open issue whose title starts with `prefix`.

    Measured 2026-12-15: ten `brain-check:` issues were open, the oldest three days
    old, every fault already gone. Nothing ever closed them -- the free check only
    opened -- so the tracker read "10 problems" while the snapshot was clean. A
    clean check now closes them, which is the only way the alarm stays readable.
    """
    q = urllib.parse.quote(f'repo:{repo} is:issue is:open in:title "{prefix}"')
    req = urllib.request.Request(
        f"https://api.github.com/search/issues?q={q}&per_page=50",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "User-Agent": "ak-brain-wake"})
    closed: list[int] = []
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            items = json.load(r).get("items") or []
    except Exception as exc:  # noqa: BLE001
        print(f"could not list issues: {exc}", file=sys.stderr)
        return closed
    for it in items:
        if not str(it.get("title", "")).startswith(prefix):
            continue
        patch = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/issues/{it['number']}",
            data=json.dumps({"state": "closed"}).encode(),
            headers={"Authorization": f"Bearer {token}",
                     "Accept": "application/vnd.github+json",
                     "User-Agent": "ak-brain-wake",
                     "Content-Type": "application/json"}, method="PATCH")
        try:
            with urllib.request.urlopen(patch, timeout=60) as r:
                if r.status == 200:
                    closed.append(int(it["number"]))
        except Exception as exc:  # noqa: BLE001
            print(f"could not close #{it['number']}: {exc}", file=sys.stderr)
    return closed


def await_ready(start_id: str, key: str, tries: int = 20, pause: float = 6.0) -> dict:
    """The POST returns a start task, not a conversation; wait for the id we can link to.

    Measured 2026-12-03: SETTING_UP_SKILLS twice, then READY after ~24 seconds.
    """
    for _ in range(tries):
        req = urllib.request.Request(
            f"{API}/api/v1/app-conversations/start-tasks?ids={start_id}",
            headers={"Authorization": f"Bearer {key}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = json.load(r)
        item = (body.get("items") or [body])[0] if isinstance(body, dict) else body[0]
        if item.get("app_conversation_id"):
            return item
        time.sleep(pause)
    return {}


def start_conversation(prompt: str, key: str, repo: str) -> dict:
    payload = {"initial_message": {"content": [{"type": "text", "text": prompt}]},
               "selected_repository": repo, "selected_branch": "main",
               "title": "brain-wake"}
    req = urllib.request.Request(
        f"{API}/api/v1/app-conversations", data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def last_wake() -> str | None:
    if not os.path.exists(LEDGER):
        return None
    last = None
    for line in open(LEDGER, encoding="utf-8"):
        if line.strip():
            last = json.loads(line).get("at")
    return last


def minutes_since(stamp: str | None) -> float:
    if not stamp:
        return 1e9
    then = datetime.fromisoformat(stamp)
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - then).total_seconds() / 60


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="wake even if one just happened")
    ap.add_argument("--min-gap-minutes", type=float, default=55.0)
    ap.add_argument("--check", action="store_true",
                    help="deterministic only: wake the rails, report faults, spend nothing")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    a = ap.parse_args()
    # GitHub registers a new cron slowly and drops fires (measured 2026-12-03: the hourly
    # cron produced zero runs in three hours while other schedules fired late). So this
    # also runs on every keepalive completion -- 96 chances a day -- and keeps itself to
    # one wake an hour by looking at its own ledger.
    if a.check:
        # K, 2026-12-03: an hourly LLM wake costs money and a clean hour does not need one.
        # Everything that catches death and silence is deterministic: dispatch the rail
        # that went quiet, name the clip nobody can publish, open an issue when either
        # happens. GitHub Actions minutes are free on a public repo, so this path is free.
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        subprocess.run([sys.executable, os.path.join(HERE, "heartbeat.py"), "--dispatch"],
                       stdin=subprocess.DEVNULL, cwd=ROOT)
        snap = snapshot()
        faults = []
        if snap["rails_asleep"]:
            faults.append(f"rails still asleep after a dispatch: {snap['rails_asleep']}")
        if snap["rails_failing"]:
            faults.append(f"rails failing (fix needed, not a retry): {snap['rails_failing']}")
        if snap["orphaned_clips"]:
            faults.append(f"clips waiting with no rail to publish them: "
                          f"{[o['key'] for o in snap['orphaned_clips']]}")
        if snap["heartbeat_error"]:
            faults.append(f"cannot measure: {snap['heartbeat_error']}")
        biz = business_fault(snap.get("business") or {})
        if biz:
            faults.append(biz)
        faults += channel_silences()
        if token:
            for f in recent_failures(a.repo, token):
                faults.append(f"red run {f['name']} at {f['at'][11:16]} {f['url']}")
        pub = subprocess.run([sys.executable, os.path.join(HERE, "check_ready_publisher.py")],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL, cwd=ROOT)
        if pub.returncode != 0:
            faults.append("ready clip with no publisher: "
                          + (pub.stdout or pub.stderr).strip().splitlines()[-1][:160])
        if not faults:
            print("ALL GREEN (free path): every rail within its cadence, no orphaned clips")
            if token and a.repo:
                closed = close_issues(a.repo, token, "brain-check:")
                if closed:
                    print(f"closed {len(closed)} stale brain-check issue(s): {closed}")
            return 0
        print("FAULT (free path):")
        for f in faults:
            print("  -", f)
        if token and a.repo:
            # Stable title per fault kind: the timestamp and run URL made every
            # recurrence a new issue, so ten of them piled up for one rail.
            title = "brain-check: " + re.sub(r"\s+at\s+\d{2}:\d{2}.*$", "",
                                            faults[0])[:60]
            if not existing_issue(a.repo, token, title):
                open_issue(a.repo, token, title,
                           "\n".join(f"- {f}" for f in faults) +
                           "\n\nMeasured by `python3 scripts/brain_wake.py --check` "
                           "(free path, no LLM).")
        return 1

    snap = snapshot()
    prompt = build_prompt(snap)
    if a.dry_run:
        # A measurement is not a wake: the gap floor belongs to the wake, not to the
        # snapshot. The automation runs this in dry-run to see the state, and the first
        # version made it skip and then hunt for --force (seven tool calls instead of one).
        print(prompt)
        return 0

    gap = minutes_since(last_wake())
    if not a.force and gap < a.min_gap_minutes:
        print(f"skipped: the last wake was {gap:.0f} min ago "
              f"(floor {a.min_gap_minutes:.0f} min)")
        return 0

    key = os.environ.get("OPENHANDS_API_KEY") or os.environ.get("OPENHANDS_CLOUD_API_KEY")
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not key:
        msg = ("The hourly brain-wake cannot start a conversation because "
               "OPENHANDS_API_KEY is not set as a repository secret. The rails still wake "
               "themselves, but nothing notices when they cannot.")
        print(msg, file=sys.stderr)
        # A red run every fifteen minutes would bury the failures this rail exists to
        # surface, so a missing credential is reported once, as an issue, and the run
        # passes. The open issue is the alarm.
        num = existing_issue(a.repo, token, "brain-wake: the agent cannot be woken") if (token and a.repo) else None
        if num:
            print(f"WAKE BLOCKED: OPENHANDS_API_KEY is not set (see issue #{num})")
        elif token and a.repo:
            open_issue(a.repo, token, "brain-wake: the agent cannot be woken",
                       msg + "\n\nSet it in Settings -> Secrets and variables -> Actions.")
            print("WAKE BLOCKED: OPENHANDS_API_KEY is not set (issue opened)")
        return 0

    try:
        res = start_conversation(prompt, key, a.repo)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()[:300]
        print(f"wake failed: HTTP {exc.code} {detail}", file=sys.stderr)
        if token and a.repo:
            open_issue(a.repo, token, "brain-wake: the wake call failed",
                       f"HTTP {exc.code}\n\n{detail}\n\nSnapshot:\n```json\n"
                       f"{json.dumps(snap, ensure_ascii=False, indent=2)}\n```")
        return 1

    cid = res.get("app_conversation_id")
    if not cid and res.get("id"):
        ready = await_ready(res["id"], key)
        cid = ready.get("app_conversation_id") or res["id"]
    with open(LEDGER, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": snap["measured_at"], "conversation": cid,
                             "clean": not snap["rails_asleep"] and not snap.get("rails_failing")
                             and not snap["orphaned_clips"],
                             "snapshot": snap}, ensure_ascii=False) + "\n")
    clean = (not snap["rails_asleep"] and not snap.get("rails_failing")
             and not snap["orphaned_clips"] and not snap["heartbeat_error"])
    print(f"woke {cid} | clean={clean}")
    if cid:
        print(f"open: https://app.all-hands.dev/canvas/conversations/{cid}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"faults={'false' if clean else 'true'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
