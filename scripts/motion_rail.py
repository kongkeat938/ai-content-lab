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

REFUSALS = ("spacing the posts out", "cap", "refus", "already live", "paused")


def key_of(story_id: str) -> str:
    return f"motion-{story_id}"


def pick_due(stories: list[str], manifest: dict) -> list[str]:
    """The story ids the manifest does not already hold, in a stable order."""
    held = manifest.get("shorts", manifest) if isinstance(manifest, dict) else {}
    keys = set(held) if isinstance(held, dict) else {e.get("video_id") for e in held}
    out = []
    for path in sorted(stories):
        sid = os.path.splitext(os.path.basename(path))[0]
        if key_of(sid) in keys:
            continue
        out.append(path)
    return out


def classify(stdout: str) -> str:
    """live / refused / error -- read from what publish_motion printed."""
    low = stdout.lower()
    if re.search(r"live: https://", low):
        return "live"
    if any(word in low for word in REFUSALS):
        return "refused"
    return "error"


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
    due = pick_due(stories, manifest)
    print(f"{args.channel}: {len(stories)} stories on disk, {len(due)} not in the manifest")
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
        verdict = classify(out)
        print(out.strip()[-500:])
        print(f"--- {sid}: {verdict}")
        if verdict != "live" and not args.dry_run:
            if verdict == "refused":
                print("the gate said wait; the next slot picks it up")
                return 0
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
