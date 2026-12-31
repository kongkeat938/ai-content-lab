#!/usr/bin/env python3
"""AF daily audit -- the 07:00 Bangkok sweep (K directive, 2026-12-27).

Owner of the sweep is this file. Every fact it prints belongs to a rail that already owns
it: `content/ch4_publish.json` (the publisher), `scripts/longform_due.RAILS` (the rail
table), `content/analytics_ledger.json` (analytics), `scripts/pcsev_next_story.py` (the
picker), and the GitHub API (run history, open issues). Nothing here re-derives a state it
can read, and a fact it cannot read is BLOCKED and red -- silence is never a pass.

K's words (2026-12-27): "ตรวจสอบสถานะงานและความคืบหน้าปัจจุบันทั้งหมดจากหลักฐานจริง ...
ห้ามอ้างความสำเร็จโดยไม่มีหลักฐาน". So the report is a table of measured values, and the
verdict is derived from them, not written by hand.

Usage:
    python3 scripts/af_daily_audit.py                     # print the report
    python3 scripts/af_daily_audit.py --json audit.json   # also write machine-readable
    python3 scripts/af_daily_audit.py --issue             # create/update today's issue
    python3 scripts/af_daily_audit.py --no-network        # fixture mode for tests
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "kongkeat938/ai-content-lab"
BKK = dt.timezone(dt.timedelta(hours=7))
UA = {"User-Agent": "AF-daily-audit/1.0"}
ISSUE_PREFIX = "AF daily audit"
GREEN, AMBER, RED, BLOCKED = "GREEN", "AMBER", "RED", "BLOCKED"
# AF's own rails only. channel_scope (K 2026-12-03, "ak ดูแล 2 ช่องพอ") says ch1/ch2 belong to
# the agent and AF must not dispatch, edit or MONITOR genx-longform, night-compilation,
# publish-batch, publish-shorts or motion-rail -- so those five never appear here, however red
# they look.
AF_RAILS = ("pcsev-af", "pcsev-drain", "pcsev-hourly", "pcsev-playlist",
            "covers-daily", "watch-hours", "analytics", "rail-due")
ORDER = {GREEN: 0, AMBER: 1, BLOCKED: 2, RED: 3}


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def parse_ts(text) -> dt.datetime | None:
    if not text:
        return None
    try:
        return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_snapshot_ts(text) -> dt.datetime | None:
    """analytics_ledger writes "2026-12-21 08:28" with no zone; it is a Bangkok stamp."""
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return dt.datetime.strptime(str(text), fmt).replace(tzinfo=BKK)
        except ValueError:
            continue
    return parse_ts(text)


def worst(verdicts) -> str:
    return max(verdicts, key=lambda v: ORDER[v]) if verdicts else GREEN


# --------------------------------------------------------------------------- checks
# Each check takes the data it needs as an argument, so a test can hand it a fixture and
# the runner can hand it the live file. No check reaches for a global.


def unbuilt_specs(root: str) -> list[str]:
    """Spec dirs with no manifest row yet -- the picker's own rule, counted."""
    rows = rows_of(read_json(os.path.join(root, "content", "ch4_publish.json"), {}) or {})
    used = {os.path.normpath(r.get("content") or "") for r in rows}
    return [os.path.relpath(d, root) for d in sorted(glob.glob(os.path.join(root, "content", "af_longform", "*")))
            if os.path.exists(os.path.join(d, "spec.json"))
            and os.path.normpath(os.path.relpath(d, root)) not in used]


def queue_floor() -> int:
    """The floor belongs to the spec guard that enforces it; importing it keeps one owner."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    from test_af_longform_specs import MIN_QUEUE
    return MIN_QUEUE


def check_queue(picker_rc: int, spec_path: str, picker_out: str, depth: int | None = None,
                floor: int | None = None) -> dict:
    if picker_rc != 0:
        return {"check": "queue", "verdict": RED,
                "evidence": f"the picker found no unbuilt spec (rc={picker_rc}): {picker_out.strip()[:160]}"}
    # A queue of one is green only until the next build records its row: measured
    # 2026-12-31, this check printed "next spec ramakien_25" while ramakien_25 was the
    # only unbuilt spec left (test_af_longform_specs.py was red on the same tree).
    if depth is not None and floor is not None and depth < floor:
        return {"check": "queue", "verdict": RED,
                "evidence": f"{depth} unbuilt spec(s), floor {floor}: the next build drains it "
                            f"(next spec {spec_path})"}
    if depth is not None:
        return {"check": "queue", "verdict": GREEN,
                "evidence": f"{depth} unbuilt spec(s), next {spec_path}"}
    return {"check": "queue", "verdict": GREEN, "evidence": f"next spec {spec_path}"}


def check_manifest(rows: list[dict], asset_ok=None, now=None) -> dict:
    """The publisher's own ledger: a published row needs its id, a built row needs its file."""
    now = now or now_utc()
    counts: dict[str, int] = {}
    for r in rows:
        counts[r.get("state", "?")] = counts.get(r.get("state", "?"), 0) + 1
    red, amber = [], []
    for r in rows:
        key, state = r.get("key"), r.get("state")
        if state == "published" and not r.get("video_id"):
            red.append(f"{key} is published with no video_id")
        if state in ("ready", "held_unwatched", "blocked") and r.get("video_url") and asset_ok:
            alive = asset_ok(r["video_url"])
            if alive is False:
                red.append(f"{key} ({state}) release asset is gone (404): {r['video_url']}")
        if state == "ready":
            made = parse_ts(r.get("created"))
            if made and (now - made).total_seconds() > 26 * 3600:
                amber.append(f"{key} has been ready for {(now - made).total_seconds() / 3600:.1f} h "
                             f"-- the drain should have published it")
    waiting = [f"{r['key']}({r.get('state')})" for r in rows
               if r.get("state") in ("held_unwatched", "blocked", "ready")]
    summary = " · ".join(f"{k} {v}" for k, v in sorted(counts.items()))
    ev = f"{len(rows)} rows: {summary}"
    if waiting:
        ev += " · waiting: " + ", ".join(waiting[:6])
    for item in red:
        ev += f" · RED {item}"
    for item in amber:
        ev += f" · AMBER {item}"
    return {"check": "manifest", "verdict": worst([RED] * len(red) + [AMBER] * len(amber)), "evidence": ev}


def _went_live_today(row: dict, today: dt.date, now: dt.datetime) -> bool:
    """The rule longform_cadence.count_today_local() applies: an id, a slot, not in the future."""
    if not row.get("video_id"):
        return False
    rel = parse_ts(row.get("publish_at")) or parse_ts(row.get("published_at"))
    return bool(rel) and rel <= now and rel.astimezone(BKK).date() == today


def check_cadence(rows: list[dict], today: dt.date, now=None, counter=None) -> dict:
    """One long-form per Bangkok day; two in one day was the 2026-12-24 defect.

    The publisher acts on longform_cadence.count_today_local(), so this check asks that
    function too and reports a disagreement instead of silently using its own answer. The
    stamp is the release slot (`publish_at`) or the upload stamp (`published_at`), never
    `created`: measured 2026-12-27, `created` said "0 live today" for a row that went live
    at 00:04 Bangkok.
    """
    if now is None:
        # One clock for both halves: `today` may be any date a caller is auditing
        # (a test, a replay), and judging it against the real clock turned a green
        # day into a false drift alarm -- measured 2026-12-28, two checks red.
        now = dt.datetime.combine(today, dt.time(23, 59, 59), tzinfo=BKK)
    if counter is None:
        from longform_cadence import count_today_local as counter

    live = [r.get("key") for r in rows if isinstance(r, dict) and _went_live_today(r, today, now)]
    owned = counter(rows, now)
    drift = "" if owned == len(live) else f" · the owner counts {owned}, this check {len(live)}"
    if len(live) > 1 or owned > 1:
        return {"check": "cadence", "verdict": RED,
                "evidence": f"{max(len(live), owned)} long-forms went live on {today}: "
                            f"{', '.join(live)}{drift}"}
    ev = f"{len(live)} long-form live today ({today} Bangkok)" + (f": {live[0]}" if live else "")
    return {"check": "cadence", "verdict": AMBER if drift else GREEN, "evidence": ev + drift}


def rail_grace(rail: str, rails: dict | None = None) -> float:
    """The grace the rail's own dispatcher acts on -- never a second, guessed threshold.

    Measured 2026-12-28: this check judged every rail at 90 min while rail-due acted on
    the rail's own value (pcsev-drain 120), so the 02:45Z fire was reported RED at 03:00
    while rail-due's log at 03:22Z said "pcsev-drain: ok -- next fire 02:45Z is not due
    yet". The monitor has to read the number that acts.
    """
    if rails is None:
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import longform_due

        rails = longform_due.RAILS
    return float((rails.get(rail) or {}).get("grace", 90))


def check_rails(rail_state: list[dict] | None, now=None, due_fn=None) -> dict:
    """Is AF's own clock still firing?

    The arithmetic is not invented here: `longform_due.should_dispatch()` already decides
    whether a rail missed a fire, and rail-due dispatches on that answer. A second threshold
    in this file would drift from the one that acts (the "monitor that guesses its own
    threshold cries wolf" lesson). A rail with no cron is a repair rail and can only be
    judged on its last conclusion.

    A watched rail that rail-due does not carry is red on its own account: its lost fires
    are reported but nothing can backfill them, so the red can never clear.
    """
    now = now or now_utc()
    if due_fn is None:
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import longform_due

        due_fn = longform_due.should_dispatch
    if rail_state is None:
        return {"check": "rails", "verdict": BLOCKED, "evidence": "no GitHub token: run history unreadable"}
    red, notes, ok = [], [], []
    for st in rail_state:
        rail, last = st["rail"], st.get("last")
        conclusion = (last or {}).get("conclusion")
        if not st.get("table"):
            if conclusion and conclusion not in ("success", "skipped"):
                red.append(f"{rail} last run {conclusion} (unscheduled repair rail)")
            else:
                ok.append(f"{rail} unscheduled")
            continue
        # A watched rail with a cron and no owner in rail-due can never be repaired: its
        # lost fire is reported here and nothing dispatches it. rail-due is the one
        # exception -- it cannot wake itself.
        if st.get("backfilled") is False and rail != "rail-due":
            red.append(f"{rail} has no backfill owner in rail-due, so a lost fire stays lost")
            continue
        if st.get("running"):
            notes.append(f"{rail} in flight")
            continue
        if conclusion and conclusion not in ("success", "skipped"):
            red.append(f"{rail} last run {conclusion}")
            continue
        due, why = due_fn(st.get("last_success"), now, False, st["table"],
                          grace_min=st.get("grace") or rail_grace(rail))
        if due:
            red.append(f"{rail} {why}")
        else:
            ok.append(rail)
    ev = f"{len(rail_state)} AF rails checked" + (f" · ok: {', '.join(ok[:6])}" if ok else "")
    for note in notes:
        ev += f" · {note}"
    for item in red:
        ev += f" · RED {item}"
    return {"check": "rails", "verdict": RED if red else GREEN, "evidence": ev}


def ledger_went_backwards(root: str, path: str = "content/analytics_ledger.json") -> int | None:
    """How many snapshots the last commit touching the ledger removed (None = cannot tell).

    Measured 2026-12-28: the ledger's last commit was a *memory* commit, and the file it wrote held
    11 snapshots with the newest at 27 Dec 15:35 while the audit two hours earlier had read a
    28 Dec 05:05 snapshot. A stale working tree pushed over the analytics rail: the number the
    whole lane is judged on lost samples, and every check still said GREEN. A count that only ever
    grows makes the loss visible instead of silent.
    """
    import subprocess

    def git(*args: str) -> str | None:
        try:
            r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                               timeout=60, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout if r.returncode == 0 else None

    revs = (git("log", "-n", "2", "--format=%H", "--", path) or "").split()
    if len(revs) < 2:
        return None
    def count(blob: str | None) -> int | None:
        if not blob:
            return None
        try:
            return len(json.loads(blob).get("snapshots") or [])
        except ValueError:
            return None
    now_n, prev_n = count(git("show", f"{revs[0]}:{path}")), count(git("show", f"{revs[1]}:{path}"))
    if now_n is None or prev_n is None:
        return None
    return max(0, prev_n - now_n)


def check_analytics(snapshots: list[dict], now=None, lost: int | None = None) -> dict:
    """Reach is measured by the analytics rail; a stale ledger means nobody is watching the
    number the whole lane is judged on."""
    now = now or now_utc()
    if not snapshots:
        return {"check": "analytics", "verdict": BLOCKED, "evidence": "no snapshot in content/analytics_ledger.json"}
    last = snapshots[-1]
    made = parse_snapshot_ts(last.get("at"))
    age_h = (now - made).total_seconds() / 3600 if made else None
    chans = {c.get("channel"): c for c in last.get("channels", [])}
    parts = []
    for name in ("ch3", "ch4"):
        c = chans.get(name)
        if c:
            parts.append(f"{name} {c.get('hours')} h / {c.get('subs_gained')} subs")
    ev = f"snapshot {last.get('at')}" + (f" ({age_h:.1f} h old)" if age_h is not None else "")
    if parts:
        ev += " · " + " · ".join(parts)
    if age_h is None:
        return {"check": "analytics", "verdict": AMBER, "evidence": ev + " · unreadable timestamp"}
    if lost:
        return {"check": "analytics", "verdict": RED,
                "evidence": ev + f" · the last commit touching the ledger REMOVED {lost} snapshot(s) -- "
                "a stale working tree was pushed over the analytics rail; re-run analytics.yml"}
    return {"check": "analytics", "verdict": AMBER if age_h > 36 else GREEN, "evidence": ev}


def render(date: dt.date, results: list[dict]) -> tuple[str, str]:
    verdict = worst([r["verdict"] for r in results])
    lines = [f"## {ISSUE_PREFIX} — {date} (Bangkok)", "",
             f"**verdict: {verdict}** — " + ", ".join(
                 f"{sum(1 for r in results if r['verdict'] == v)} {v.lower()}" for v in (RED, BLOCKED, AMBER)
                 if any(r['verdict'] == v for r in results)), "",
             "| check | verdict | evidence |", "|---|---|---|"]
    for r in results:
        lines.append(f"| {r['check']} | {r['verdict']} | {r['evidence']} |")
    lines += ["", "_Every number above is read from the rail that owns it; a check that could "
                  "not be read says BLOCKED and turns the verdict red._", "",
              "_Scope: this sweep covers the channel. The brain half (af_eval, the memory gate, the "
              "registry) is not reachable from here -- AX_MASTER_BRAIN is private and out of Action "
              "minutes -- so it runs when a session opens, not on this clock._"]
    return verdict, "\n".join(lines)


# --------------------------------------------------------------------------- readers


def read_json(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def rows_of(manifest: dict) -> list[dict]:
    if not isinstance(manifest, dict):
        return []
    return manifest.get("videos") or manifest.get("entries") or []


def picker(root: str) -> tuple[int, str, str]:
    try:
        out = subprocess.run([sys.executable, os.path.join(root, "scripts", "pcsev_next_story.py")],
                             capture_output=True, text=True, timeout=120,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:  # noqa: BLE001 - reported, not hidden
        return 9, "", f"picker did not run: {exc}"
    lines = [l for l in out.stdout.strip().splitlines() if l.strip()]
    spec = lines[0] if lines else ""
    return out.returncode, spec, (out.stdout + out.stderr)[-400:]


def api(url: str, token: str | None):
    req = urllib.request.Request(url, headers={**UA, **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.load(r)


def asset_probe(token: str | None):
    """The release asset is public, so this needs no token; a 404 means the file is gone."""

    def probe(url: str) -> bool | None:
        try:
            req = urllib.request.Request(url, method="HEAD", headers=UA)
            with urllib.request.urlopen(req, timeout=30):
                return True
        except urllib.error.HTTPError as exc:
            return exc.code != 404
        except (urllib.error.URLError, TimeoutError, OSError):
            return None  # unknown is not dead
    return probe


def rail_state(token: str | None) -> list[dict] | None:
    """One record per AF rail: its own cron table, newest run, and the timestamp of its last
    success -- the three inputs longform_due acts on."""
    if not token:
        return None
    try:
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import longform_due  # owner of the rail table and of should_dispatch()

        crons, rails = longform_due.crons, longform_due.RAILS
    except Exception:  # noqa: BLE001 - reported as BLOCKED
        return None
    out = []
    for rail in AF_RAILS:
        table = crons(os.path.join(ROOT, ".github", "workflows", f"{rail}.yml"))
        entry = {"rail": rail, "table": table, "last": None, "last_success": None,
                 "running": False, "grace": rail_grace(rail, rails),
                 "backfilled": rail in rails}
        try:
            runs = api(f"https://api.github.com/repos/{REPO}/actions/workflows/{rail}.yml/runs?per_page=10",
                       token).get("workflow_runs") or []
        except (urllib.error.URLError, TimeoutError, ValueError):
            entry["unreadable"] = True
            out.append(entry)
            continue
        entry["running"] = any(r.get("status") != "completed" for r in runs)
        done = [r for r in runs if r.get("status") == "completed"]
        entry["last"] = done[0] if done else (runs[0] if runs else None)
        win = next((r for r in done if r.get("conclusion") == "success"), None)
        entry["last_success"] = parse_ts((win or {}).get("created_at"))
        out.append(entry)
    return out


def audit(root: str, token: str | None, network: bool = True, now=None) -> dict:
    now = now or now_utc()
    today = now.astimezone(BKK).date()
    rc, spec, out = picker(root)
    rt = rc if spec else (rc or 1)
    results = [check_queue(rt, spec, out, depth=len(unbuilt_specs(root)), floor=queue_floor())]

    rows = rows_of(read_json(os.path.join(root, "content", "ch4_publish.json"), {}) or {})
    results.append(check_manifest(rows, asset_probe(token) if network else None, now))
    results.append(check_cadence(rows, today))

    results.append(check_rails(rail_state(token) if network else None, now))

    ledger = read_json(os.path.join(root, "content", "analytics_ledger.json"), {}) or {}
    results.append(check_analytics(ledger.get("snapshots") or [], now,
                                    lost=ledger_went_backwards(ROOT)))
    return {"at": now.isoformat(), "date": str(today), "results": results}


# --------------------------------------------------------------------------- publishing


def gh(method: str, path: str, token: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}{path}", data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}",
                                          "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json", **UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.load(r)


def publish_issue(title: str, body: str, verdict: str, token: str) -> str:
    existing = [i for i in gh("GET", "/issues?state=open&per_page=100", token)
                if i.get("title") == title]
    if existing:
        gh("PATCH", f"/issues/{existing[0]['number']}", token, {"body": body})
        return f"updated #{existing[0]['number']}"
    created = gh("POST", "/issues", token, {
        "title": title, "body": body,
        "labels": ["bug"] if verdict in (RED, BLOCKED) else []})
    return f"opened #{created['number']}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--issue", action="store_true")
    ap.add_argument("--no-network", action="store_true")
    args = ap.parse_args()

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    report = audit(args.root, token, network=not args.no_network)
    verdict, body = render(report["date"], report["results"])
    report["verdict"] = verdict
    print(body)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1)
    if args.issue:
        if not token:
            print("no token: cannot open the issue", file=sys.stderr)
            return 2
        try:
            print(publish_issue(f"{ISSUE_PREFIX} — {report['date']}", body, verdict, token))
        except Exception as exc:  # noqa: BLE001 - a report nobody can read is the failure
            print(f"cannot publish the issue: {exc}", file=sys.stderr)
            return 2
        # The sweep's verdict is data, not the job's status. A nonzero exit on RED would make
        # rail-due treat a completed sweep as a broken rail and re-dispatch it every hour.
        # The report is the alarm: the issue is labelled `bug` and the run page is annotated.
        if verdict in (RED, BLOCKED):
            print(f"::error::{ISSUE_PREFIX} {report['date']}: {verdict} -- see the issue")
        else:
            print(f"::notice::{ISSUE_PREFIX} {report['date']}: {verdict}")
        return 0
    return 1 if verdict in (RED, BLOCKED) else 0


if __name__ == "__main__":
    raise SystemExit(main())
