#!/usr/bin/env python3
"""Which channels ak runs, in one place.

K, 2027-01-02 18:18Z: "ทำช่อง pcsev ช่องเดียวเท่านั้น". The publish paths read this instead
of carrying their own list, so a second channel cannot creep back in through a workflow
default: `content/CHANNELS_ACTIVE.json` is the only place a channel is added or retired.

    python3 scripts/channel_scope.py kongkeat   -> 0 active
    python3 scripts/channel_scope.py dharma     -> 1 retired (prints why)
    exit 2 BLIND when the file cannot be read
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCOPE = os.path.join(os.path.dirname(HERE), "content", "CHANNELS_ACTIVE.json")


def load(path: str = SCOPE) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def active(path: str = SCOPE) -> list:
    return list(load(path).get("active") or [])


def is_active(name: str, path: str = SCOPE) -> bool:
    return name in active(path)


def why_retired(name: str, path: str = SCOPE) -> str:
    return str((load(path).get("retired") or {}).get(name) or "")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(" ".join(active()))
        return 0
    name = argv[0]
    try:
        if is_active(name):
            print(f"active: {name}")
            return 0
        print(f"retired: {name} -- {why_retired(name) or 'not in the active list'}")
        return 1
    except (OSError, ValueError) as e:
        print(f"BLIND: {SCOPE}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
