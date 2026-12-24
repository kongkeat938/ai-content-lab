#!/usr/bin/env python3
"""The next Short AF has not published yet -- so the rail needs no input.

PCSEV is AF's channel (content/OWNERS.json, K 2026-12-01) and the agent's Shorts matrix may
not touch it. That left pcsev-short-af.yml dispatch-only: somebody had to name a file, and on
2026-12-24 the third rm04 clip had been sitting ready since 12-15 because nobody did.

    python3 scripts/af_shorts_next.py        # {"file":..., "title":..., "description":...}
    python3 scripts/af_shorts_next.py --list # every unpublished clip, oldest path first

Exit 3 = nothing waiting, which is a wait, not a failure. A clip needs a .title.txt next to
it: a Short published with a guessed title is worse than one that waits.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
POOL = os.path.join(ROOT, "content", "af_shorts")
RECORD = os.path.join(POOL, "uploaded.json")


def published_files(record: str = RECORD) -> set[str]:
    """Basenames already recorded as uploaded, any channel."""
    if not os.path.exists(record):
        return set()
    d = json.load(open(record, encoding="utf-8"))
    rows = d.get("uploads") if isinstance(d, dict) else d
    out = set()
    for r in rows or []:
        f = (r or {}).get("file") or ""
        if f:
            out.add(os.path.basename(f))
    return out


def candidates(pool: str = POOL, record: str = RECORD) -> list[dict]:
    """Every clip with a title that is not in the record, oldest path first."""
    done = published_files(record)
    out = []
    for path in sorted(glob.glob(os.path.join(pool, "**", "*.mp4"), recursive=True)):
        if os.path.basename(path) in done:
            continue
        tpath = os.path.splitext(path)[0] + ".title.txt"
        if not os.path.exists(tpath):
            continue
        title = open(tpath, encoding="utf-8").read().strip()
        if not title:
            continue
        dpath = os.path.splitext(path)[0] + ".desc.txt"
        desc = open(dpath, encoding="utf-8").read().strip() if os.path.exists(dpath) else ""
        out.append({"file": os.path.relpath(path, ROOT), "title": title,
                    "description": desc, "bytes": os.path.getsize(path)})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--pool", default=POOL)
    ap.add_argument("--record", default=RECORD)
    a = ap.parse_args(argv)
    todo = candidates(a.pool, a.record)
    if a.list:
        for c in todo:
            print(f"{c['file']}\t{c['bytes']}\t{c['title'][:60]}")
        return 0
    if not todo:
        print("nothing waiting: every clip in content/af_shorts/ is already in the record")
        return 3
    print(json.dumps(todo[0], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
