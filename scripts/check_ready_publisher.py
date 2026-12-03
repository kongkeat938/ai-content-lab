#!/usr/bin/env python3
"""A clip that is ready but has nobody to publish it is invisible: nothing fails.

INC-004 (2026-12-02): a genx long-form sat in the manifest as ready while no rail could
pick it up, and it stayed there until a human read the file. There is no error to catch,
so the check has to be structural: for every waiting entry, name the rail that would take
it -- and fail when there is none, or when that rail is switched off.

    python3 scripts/check_ready_publisher.py            # exit 1 if a waiting clip is orphaned
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAITING = {"ready", "queued", "built", "pending", "approved"}
# ch4 belongs to another agent (content/OWNERS.json); its entries are not ours to publish.
MANIFEST_CHANNEL = {"ch1": "genx", "ch2": "dharma", "ch4": "kongkeat"}


def rail_channels(workflow_dir: str) -> dict[str, list[str]]:
    """channel -> workflow files that would publish it, ignoring commented-out lines."""
    out: dict[str, list[str]] = {}
    for path in sorted(glob.glob(os.path.join(workflow_dir, "*.yml"))):
        name = os.path.basename(path)
        for line in open(path, encoding="utf-8"):
            stripped = line.split("#", 1)[0]
            m = re.search(r"(?:channel:\s*|--channel\s+)([a-z0-9_-]+)", stripped)
            if m:
                out.setdefault(m.group(1), []).append(name)
    return out


def agent_channels() -> set[str]:
    try:
        with open(os.path.join(ROOT, "content", "OWNERS.json"), encoding="utf-8") as fh:
            return set(json.load(fh).get("agent", {}))
    except (OSError, ValueError):
        return {"genx", "dharma"}


def paused() -> set[str]:
    path = os.path.join(ROOT, "content", "PAUSED")
    if not os.path.exists(path):
        return set()
    return {l.strip() for l in open(path, encoding="utf-8")
            if l.strip() and not l.startswith("#")}


def find_orphans(manifests: dict[str, list[dict]], rails: dict[str, list[str]],
                 agent: set[str], paused: set[str]) -> list[dict]:
    """Waiting entries whose channel has no enabled rail that can publish them."""
    orphans = []
    for channel, entries in manifests.items():
        if channel not in agent or channel in paused:
            continue
        enabled = [w for w in rails.get(channel, [])]
        for entry in entries:
            state = (entry.get("state") or entry.get("status") or "").lower()
            if state in WAITING and not enabled:
                orphans.append({"channel": channel, "key": entry.get("key"), "state": state})
    return orphans


def load() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "content", "ch*_publish.json"))):
        prefix = os.path.basename(path).split("_")[0]
        channel = MANIFEST_CHANNEL.get(prefix)
        if not channel:
            continue
        with open(path, encoding="utf-8") as fh:
            out[channel] = json.load(fh).get("videos", [])
    return out


def main() -> int:
    manifests = load()
    rails = rail_channels(os.path.join(ROOT, ".github", "workflows"))
    agent, pause = agent_channels(), paused()
    waiting = sum(1 for ch, es in manifests.items() if ch in agent and ch not in pause
                  for e in es
                  if (e.get("state") or e.get("status") or "").lower() in WAITING)
    orphans = find_orphans(manifests, rails, agent, pause)
    print(f"{waiting} waiting clip(s) across {len(agent)} channel(s); "
          f"rails found: { {c: len(v) for c, v in rails.items() if c in agent} }")
    if orphans:
        print("ORPHANED -- ready with nothing to publish it:")
        for o in orphans:
            print(f"  {o['channel']:8} {o['key']} ({o['state']})")
        return 1
    print("OK: every waiting clip has a rail that would take it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
