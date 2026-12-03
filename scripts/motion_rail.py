#!/usr/bin/env python3
"""Publish the queued motion Stories on a schedule, paced by their own gates.

`publish_motion.py` was written as the rail for the animated-still Shorts, but
nothing called it on a schedule: measured 2026-12-01, dharma had four uploads in
24 h of which three came from another rail while the motion stories sat unposted
for five days. A tool nobody schedules is not a rail.

This driver holds no rule of its own. It picks the stories the manifest does not
already hold, hands each one to `publish_motion.py`, and stops at the first
refusal -- the cap, the 2 h gap, the standard, the repeat ledgers. A refusal is
the rail working, so it exits 0 and waits for the next slot.

    python3 scripts/motion_rail.py --dry-run          # what would go
    python3 scripts/motion_rail.py --per-run 1        # publish at most one
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import publish_shorts as PS  # noqa: E402

MOTION_DIR = os.path.join(ROOT, "content", "motion")

REFUSALS = ("spacing the posts out", "cap", "refus", "already live", "paused",
            "no unused bed", "holding")

MIN_HOOK = 10  # shorter than this and a substring match means nothing


def key_of(story_id: str) -> str:
    return f"motion-{story_id}"


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def _channel_of(story: dict) -> str | None:
    """The channel a story's genre belongs to, or None when the genre is unknown."""
    try:
        import publish_motion
        return publish_motion.GENRE_CHANNEL.get(story.get("genre"))
    except Exception:
        return None


def pick_due(stories: list[str], manifest: dict, live_titles: tuple[str, ...] = (),
             channel: str | None = None) -> list[str]:
    """The stories neither the manifest nor the live channel already holds.

    The manifest alone is not enough: measured 2026-12-01 it ended at 2026-11-26
    while the channel had four newer uploads, and the four motion stories posted
    by hand were never in it -- so a manifest-only check would have posted 01-04
    a second time. The live title carries the story's own hook, so a story whose
    hook is already spoken on the channel is not due, whoever uploaded it.
    """
    held = manifest.get("shorts", manifest) if isinstance(manifest, dict) else {}
    keys = set(held) if isinstance(held, dict) else {e.get("video_id") for e in held}
    titles = [_norm(t) for t in live_titles]
    out = []
    for path in sorted(stories):
        sid = os.path.splitext(os.path.basename(path))[0]
        if key_of(sid) in keys:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                story = json.load(fh)
        except (OSError, ValueError):
            continue
        # A story's genre names the channel it was written for, and publish_motion
        # refuses the mismatch by exiting on it -- so without this filter the rail
        # picked a genx story for dharma, took the refusal as an error, and failed
        # every run (measured 2026-12-03: three failures in a row, all story 03).
        if channel and _channel_of(story) not in (None, channel):
            continue
        hook = _norm(story.get("hook", ""))
        if len(hook) >= MIN_HOOK and any(hook in t for t in titles):
            continue
        out.append(path)
    return out


def live_titles(slug: str, fetch=None) -> tuple[str, ...]:
    """Every title the channel currently holds. Raises when it cannot tell."""
    fetch = fetch or _fetch_titles
    return tuple(fetch(slug))


def _fetch_titles(slug: str) -> list[str]:
    import yt_auth
    from googleapiclient.discovery import build
    import sync_upload_log as S

    cfg = PS.CHANNELS[slug]
    yt_auth.TOKEN_PATH = os.path.expanduser(f"~/.config/content-lab/yt_token_{slug}.json")
    creds = yt_auth.load_credentials(cfg["channel_id"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    S.check_identity(yt, cfg["channel_id"])
    return [item["title"] for item in S.live_items(yt, cfg["channel_id"])]


def classify(stdout: str) -> str:
    """live / dry / refused / error -- read from what publish_motion printed."""
    low = stdout.lower()
    if re.search(r"live: https://", low):
        return "live"
    if "dry run" in low:
        return "dry"
    if any(word in low for word in REFUSALS):
        return "refused"
    return "error"


def verdict_for(stdout: str, dry_run: bool = False) -> str:
    """What a run did. publish_motion prints no marker in a dry run, so the mode
    the driver asked for is the only evidence that nothing was uploaded."""
    verdict = classify(stdout)
    if dry_run and verdict == "error":
        return "dry"
    return verdict


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="dharma", choices=list(PS.CHANNELS))
    ap.add_argument("--per-run", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = PS.CHANNELS[args.channel]
    with open(cfg["manifest"], encoding="utf-8") as fh:
        manifest = json.load(fh)
    stories = glob.glob(os.path.join(MOTION_DIR, "*.json"))
    try:
        titles = live_titles(args.channel)
    except Exception as exc:  # noqa: BLE001 - a blind check must not publish
        print(f"BLIND: cannot read the channel's own titles ({type(exc).__name__}: "
              f"{str(exc)[:90]}) -- holding every story", file=sys.stderr)
        return 2
    due = pick_due(stories, manifest, titles, channel=getattr(a, "channel", None))
    print(f"{args.channel}: {len(stories)} stories on disk, {len(titles)} titles live, "
          f"{len(due)} not on the channel")
    if not due:
        return 0

    for path in due[:args.per_run]:
        sid = os.path.splitext(os.path.basename(path))[0]
        cmd = [sys.executable, os.path.join(HERE, "publish_motion.py"),
               "--story", path, "--channel", args.channel]
        if args.dry_run:
            cmd.append("--dry-run")
        print(f"--- {sid}: {' '.join(cmd[1:])}")
        r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        out = (r.stdout or "") + (r.stderr or "")
        verdict = verdict_for(out, args.dry_run)
        print(out.strip()[-500:])
        print(f"--- {sid}: {verdict}")
        if verdict not in ("live", "dry") and not args.dry_run:
            if verdict == "refused":
                print("the gate said wait; the next slot picks it up")
                return 0
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
