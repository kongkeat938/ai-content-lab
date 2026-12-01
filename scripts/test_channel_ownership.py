#!/usr/bin/env python3
"""K, 2026-12-01: the agent keeps two channels, AF takes PCSEV.

Two owners in one repository is exactly how a channel drifts back: a matrix entry
here, a schedule there, and the agent is producing for a channel it no longer owns
while AF publishes to the same one. This guard makes the split checkable:

    * every AF-owned channel is named in content/PAUSED   (the agent's rails refuse it)
    * no AF-owned channel is in an agent rail's matrix    (nothing is left producing)
    * no agent-owned channel is in content/PAUSED         (the two channels keep working)
    * every name in OWNERS.json exists in channels.json   (a typo cannot pass silently)

    python3 scripts/test_channel_ownership.py
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

AGENT_RAILS = ("publish-shorts.yml", "grow-shorts-pool.yml")

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def read_json(*parts: str) -> dict:
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return json.load(fh)


def paused() -> set[str]:
    try:
        with open(os.path.join(ROOT, "content", "PAUSED"), encoding="utf-8") as fh:
            return {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}
    except OSError:
        return set()


def matrix_names(workflow: str) -> set[str]:
    path = os.path.join(ROOT, ".github", "workflows", workflow)
    text = open(path, encoding="utf-8").read()
    return set(re.findall(r"^\s*-\s*channel:\s*(\S+)\s*$", text, re.M))


def main() -> int:
    owners = read_json("content", "OWNERS.json")
    registry = {c["slug"]: c for c in read_json("channels.json")["channels"]}
    af = set(owners.get("af") or {})
    agent = set(owners.get("agent") or {})
    p = paused()

    print(f"owners: agent={sorted(agent)} af={sorted(af)}")
    check("every owned name exists in channels.json", (af | agent) <= set(registry),
          str((af | agent) - set(registry)))
    check("no channel is owned twice", not (af & agent), str(af & agent))

    # AF's channel must be paused for the agent: PAUSED is the agent's refusal switch,
    # and ch4 is spelled two ways — the long-form slug and the Shorts key.
    for slug in sorted(af):
        needed = {slug, "kongkeat"} if slug == "kongkeat-story" else {slug}
        missing = needed - p
        check(f"AF channel {slug} is refused by the agent (content/PAUSED)",
              not missing, f"missing from PAUSED: {sorted(missing)}")

    for slug in sorted(agent):
        check(f"agent channel {slug} is not paused", slug not in p)

    for wf in AGENT_RAILS:
        present = matrix_names(wf)
        check(f"{wf} produces for no AF-owned channel", not (present & af), str(present & af))

    print()
    if FAILS:
        print(f"FAIL: {len(FAILS)} check(s) failed: {FAILS}")
        return 1
    print("OK: the agent produces for two channels only; PCSEV belongs to AF")
    return 0


if __name__ == "__main__":
    sys.exit(main())
