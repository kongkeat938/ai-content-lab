#!/usr/bin/env python3
"""Guard the Shorts rail against a flood.

Measured 2026-11-05: a pool-grow commit triggered publish-shorts on push with no
per-run cap, so it uploaded 89 Shorts in one day. That day's median views fell to
1, against 206-1007 on drip days -- the Shorts feed throttles a channel that
floods. Two things allowed it, and this guard locks both:

  1. `--per-run` defaulted to 0 ("all due"). A missing cap must not mean "all".
  2. publish-shorts listed its own manifests under `push.paths`, so each publish
     re-triggered itself and a pool grow cascaded.

    python3 scripts/test_publish_shorts_cap.py    # exit 0 = safe
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(HERE, "publish_shorts.py")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "publish-shorts.yml")
MAX_DEFAULT = 5  # a drip; anything larger is a flood in waiting


def fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    sys.exit(1)


def check_one_upload_is_one_stamp() -> None:
    """Two clocks stamp one upload, and the cap must not read that as two posts.

    Measured 2026-12-23: dharma's Short 358 left 08:46:55 (the rail's clock) and
    08:47:37 (YouTube's publishedAt, added by the reconciler). With one older stamp
    from a motion post the cap read 3/2 against a cap of 2 and dharma stayed silent
    for 20 h -- the day's quota was spent, then the cap refused to use the next one.
    """
    sys.path.insert(0, HERE)
    import publish_shorts as ps

    cfg = ps.CHANNELS["dharma"]
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "upload_log.json")
        now = datetime.now(timezone.utc).replace(microsecond=0)
        two_h_ago = (now - timedelta(hours=2)).isoformat()
        pair_a = now.isoformat()
        pair_b = (now + timedelta(seconds=42)).isoformat()
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"channels": {cfg["channel_id"]: [two_h_ago, pair_a, pair_b]}}, fh)
        o_log, o_seed = ps.UPLOAD_LOG, ps._seed_ledger
        ps.UPLOAD_LOG = path
        ps._seed_ledger = lambda *a, **k: None
        try:
            n = ps.uploads_in_last_24h(cfg["channel_id"], cfg["manifest"])
        finally:
            ps.UPLOAD_LOG, ps._seed_ledger = o_log, o_seed
        if n != 2:
            fail(f"three stamps inside 24 h, two of them one upload, counted {n}")
    print("ok   one upload stamped by two clocks counts once")


def check_cap_counts_every_ledger_key() -> None:
    """A stamp written under the channel's slug must count against the cap.

    Measured 2026-11-24: publish_motion.py and remake_shorts.py call
    note_upload(slug), so their uploads landed under "dharma" while the cap read
    "UCM3QO5L_...". uploads_in_last_24h() returned 0 with three dharma uploads
    inside the window -- the other rails could push a channel past DAILY_CAP.
    """
    sys.path.insert(0, HERE)
    import publish_shorts as ps

    cfg = ps.CHANNELS["dharma"]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "upload_log.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"channels": {"dharma": [now]}}, fh)
        o_log, o_seed = ps.UPLOAD_LOG, ps._seed_ledger
        ps.UPLOAD_LOG = path
        ps._seed_ledger = lambda *a, **k: None
        try:
            n = ps.uploads_in_last_24h(cfg["channel_id"], cfg["manifest"])
            gap = ps.hours_since_last_upload(cfg["channel_id"], cfg["manifest"])
        finally:
            ps.UPLOAD_LOG, ps._seed_ledger = o_log, o_seed
    if n != 1:
        fail(f"an upload recorded under the slug 'dharma' is invisible to the cap "
             f"(counted {n}, expected 1) -- the motion/remake rails bypass DAILY_CAP")
    if gap is None:
        fail("hours_since_last_upload() ignores a stamp recorded under the slug")
    print("ok   an upload recorded under the channel slug counts against the cap")


def check_cap_reads_the_slug_a_rail_passes() -> None:
    """The cap must count the same uploads whichever key the caller passes.

    Measured 2026-12-15: every rail calls the cap with the channel *slug*
    (`--channel dharma`), while `note_upload` stamps under the channel *id*, so
    `_ledger_keys("dharma")` returned only the stale slug list (last stamp
    2026-11-23) and `uploads_in_last_24h()` answered 0 forever. dharma published
    four Shorts in 24 h against its cap of two (2026-12-14 04:00, 07:24, 11:50,
    20:01 UTC) and `hours_since_last_upload()` returned None, so the 2 h spacing
    was gone too.
    """
    sys.path.insert(0, HERE)
    import publish_shorts as ps

    cfg = ps.CHANNELS["dharma"]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    o_log, o_seed = ps.UPLOAD_LOG, ps._seed_ledger
    try:
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "upload_log.json")
            # note_upload() writes under the channel id; the stale slug list is what
            # the old code read instead, and its stamps are long expired.
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"channels": {cfg["channel_id"]: [now],
                                        "dharma": ["2026-11-23T09:18:27+00:00"]}}, fh)
            ps.UPLOAD_LOG = path
            ps._seed_ledger = lambda *a, **k: None
            by_slug = ps.uploads_in_last_24h("dharma", cfg["manifest"])
            gap = ps.hours_since_last_upload("dharma", cfg["manifest"])
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "upload_log.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"channels": {cfg["channel_id"]: [now], "dharma": [now]}}, fh)
            ps.UPLOAD_LOG = path
            by_id = ps.uploads_in_last_24h(cfg["channel_id"], cfg["manifest"])
    finally:
        ps.UPLOAD_LOG, ps._seed_ledger = o_log, o_seed
    if by_slug != 1:
        fail(f"uploads_in_last_24h('dharma') counted {by_slug} with one upload stamped "
             f"under the channel id -- the rail calls the cap by slug, so the cap is "
             f"never enforced")
    if by_id != 1:
        fail(f"uploads_in_last_24h(channel_id) counted {by_id}; the union must count "
             f"one upload stamped under both keys once")
    if gap is None:
        fail("hours_since_last_upload('dharma') ignores a stamp under the channel id")
    print("ok   the cap counts one upload once, called by slug or by channel id")


def main() -> int:
    src = open(SCRIPT, encoding="utf-8").read()
    m = re.search(r'add_argument\("--per-run",\s*type=int,\s*default=(\d+)', src)
    if not m:
        fail("could not find the --per-run default in publish_shorts.py")
    default = int(m.group(1))
    if default == 0:
        fail("--per-run defaults to 0 = upload ALL due; a missing cap must not flood")
    if default > MAX_DEFAULT:
        fail(f"--per-run default {default} exceeds the safe drip ({MAX_DEFAULT})")

    m = re.search(r"MIN_GAP_HOURS\s*=\s*([\d.]+)", src)
    if not m:
        fail("publish_shorts.py has no MIN_GAP_HOURS; posts could go out back to back")
    gap = float(m.group(1))
    if gap < 1.0:
        fail(f"MIN_GAP_HOURS {gap} is too small to space posts apart")

    wf = open(WORKFLOW, encoding="utf-8").read()
    push = wf.split("push:", 1)[1].split("permissions:", 1)[0] if "push:" in wf else ""
    for line in push.splitlines():
        stripped = line.strip().lstrip("- ").strip().strip('"')
        if stripped.startswith("content/ch") and stripped.endswith("_shorts.json") \
                and "/shorts/" not in stripped:
            fail(f"push.paths lists the workflow's own output manifest: {stripped} "
                 "(each publish would re-trigger the next)")

    # K's rule (2026-11-09): one clip, wait, then read the result. The foreman must
    # never dispatch a run that posts more than one, or the "wait and check" step
    # has nothing to check -- the burst is what it exists to prevent.
    fm = open(os.path.join(HERE, "foreman.py"), encoding="utf-8").read()
    m = re.search(r'publish-shorts",\s*\{"per_run":\s*"(\d+)"', fm)
    if not m:
        fail("foreman.py does not dispatch publish-shorts with a per_run value")
    if int(m.group(1)) > 1:
        fail(f"foreman posts {m.group(1)} Shorts per dispatch; K's rule is one at a "
             "time (post, wait 2-3 h, read the result)")

    # The upload path labels every Short with hook_shape(), which lives in pace and
    # is imported inside a try (so the rail still runs when the gate cannot). That
    # made a NameError on the real upload path (measured 2026-11-10: genx Publish
    # step failed with "name 'hook_shape' is not defined"). publish_shorts must
    # define it at module scope, not rely on the guarded import.
    import ast
    tree = ast.parse(src)
    top = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if "hook_shape" not in top:
        fail("publish_shorts.py does not define hook_shape() at module scope; the "
             "upload path will NameError when pace is unavailable")
    if not re.search(r"hook_shape\(", src.split("def hook_shape", 1)[1]):
        fail("hook_shape() is defined but never called")

    print(f"OK: per-run default {default}, min gap {gap}h, no self-triggering manifest, "
          f"foreman posts {m.group(1)}/dispatch, hook_shape defined locally")
    check_cap_counts_every_ledger_key()
    check_one_upload_is_one_stamp()
    check_cap_reads_the_slug_a_rail_passes()
    check_each_channel_reads_its_own_cap()
    check_dry_run_writes_no_state()
    check_no_push_trigger()
    check_remote_manifest_before_build()
    return 0


def check_each_channel_reads_its_own_cap() -> None:
    """A channel that states `daily_cap` must be held to it; the others stay at the
    shared ceiling. Swept from CHANNELS, never from a hardcoded list -- a new channel
    with its own number is covered the day it lands, and one that forgets the key
    silently inherits the ceiling (measured 2026-11-28: the third post of a day had
    a median of 9.6 views/day against 16.3 for one or two)."""
    sys.path.insert(0, HERE)
    import publish_shorts as ps

    for slug, spec in ps.CHANNELS.items():
        cap = ps.daily_cap(spec)
        want = spec.get("daily_cap", ps.DAILY_CAP)
        if cap != want:
            fail(f"{slug}: daily_cap() returned {cap}, the spec says {want}")
        if not isinstance(cap, int) or cap < 1:
            fail(f"{slug}: daily_cap() returned {cap!r}; a cap must be a positive int")
        if cap > ps.DAILY_CAP:
            fail(f"{slug}: daily_cap() {cap} is above the shared ceiling {ps.DAILY_CAP}; "
                 "a channel may only go slower, never faster")
    if ps.daily_cap({}) != ps.DAILY_CAP:
        fail("a spec without daily_cap must inherit the shared ceiling")
    if ps.daily_cap({"daily_cap": 1}) != 1:
        fail("an explicit daily_cap is ignored")
    # The gate must use the resolved value, not the module constant directly.
    src = open(SCRIPT, encoding="utf-8").read()
    if "room = max(DAILY_CAP - already" in src:
        fail("publish_shorts.py still computes room from DAILY_CAP, so a per-channel "
             "cap is never enforced")
    arms = {slug: ps.daily_cap(spec) for slug, spec in ps.CHANNELS.items()}
    print(f"OK: per-channel caps {arms} (ceiling {ps.DAILY_CAP})")


def check_dry_run_writes_no_state() -> None:
    """`--dry-run` must not append to the live reception ledger.

    Measured 2026-11-28: a dry run did, so an uncommitted `content/reception/<ch>.json`
    appeared and the next rebase hit a conflict on rail-written state. The write is
    reached before the dry-run return, so the guard checks the write is gated."""
    src = open(SCRIPT, encoding="utf-8").read()
    if "_write_reception(" not in src:
        return
    i = src.index("pace._write_reception(")
    window = src[max(0, i - 700):i]
    if "not args.dry_run" not in window:
        fail("publish_shorts.py writes the reception ledger before the dry-run return; "
             "a --dry-run then edits tracked state")
    print("ok   a dry run does not write the reception ledger")


def check_no_push_trigger() -> None:
    """A code change must not publish a video by itself.

    Measured 2026-11-28 04:46 UTC: a pool-grow push and a merge touching
    publish_shorts.py both fired the rail while a manual run was in flight, and
    script 163 went up twice, three seconds apart. The rail now runs on its schedule
    and an explicit dispatch only.

    K, 2027-01-02: PCSEV is the only channel, so publish-shorts is retired (its cron is
    gone, workflow_dispatch stays for inspection) and the live Shorts rail is
    pcsev-short-af. The property is checked on the rail that publishes now, and the
    retired one must stay dispatch-only -- a push trigger there would still publish a
    Short for a channel nobody runs.
    """
    for name, must_schedule in (("publish-shorts.yml", False), ("pcsev-short-af.yml", True)):
        text = open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8").read()
        on_block = text.split("\non:", 1)[1].split("\npermissions:", 1)[0]
        if re.search(r"^\s{2}push:\s*$", on_block, re.M):
            fail(f"{name} still has a push trigger; a commit can publish a video "
                 f"while another runner is building the same clip")
        if "workflow_dispatch:" not in on_block:
            fail(f"{name} lost its workflow_dispatch trigger")
        if must_schedule:
            if not re.search(r"^\s{2}schedule:", on_block, re.M):
                fail(f"{name} has no schedule; nothing publishes a Short for PCSEV")
        elif re.search(r"^\s{2}schedule:", on_block, re.M):
            fail(f"{name} is retired but still scheduled; a clock on a retired rail is how "
                 f"the old channel scope came back")
    print("ok   the live Shorts rail runs on schedule + dispatch only, and the retired one "
          "has no clock and no push")


def check_remote_manifest_before_build() -> None:
    """The pick must ask origin/main, not only the local manifest.

    The local tree can be behind (measured 2026-11-28: 35 commits), which is how the
    same script was published twice -- the manifest on disk still said "unpublished"."""
    src = open(SCRIPT, encoding="utf-8").read()
    if "def published_on_origin(" not in src:
        fail("publish_shorts.py has no published_on_origin(); a stale tree can "
             "re-publish a clip another runner already posted")
    head, tail = src.split("def published_on_origin(", 1)
    loop = tail.split("for s in todo:", 1)[-1]
    if "published_on_origin(args.channel, sid)" not in loop:
        fail("published_on_origin() is defined but never called in the publish loop")
    i = loop.index("published_on_origin(args.channel, sid)")
    j = loop.index("make_short.py")
    if i > j:
        fail("the remote check runs after the build starts; it must reject before "
             "spending a render")
    print("ok   the publish loop checks origin/main before building")


if __name__ == "__main__":
    raise SystemExit(main())
