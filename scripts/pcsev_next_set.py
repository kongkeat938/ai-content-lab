#!/usr/bin/env python3
"""Pick the content set the next PCSEV build should use.

The workflow used to hard-code one set (`content/ch4_solve_06`), so the day after
that set went live every scheduled run died in ten seconds on the repeat gate —
a gate waiting for an artefact nothing produced. This picks the next set instead:

  1. the first `content/ch4_solve_*` with no entry in content/ch4_publish.json,
  2. else the first one whose entries are all held (never reached YouTube),
  3. else exit 3: the supply is exhausted and a person must write a new set.

Exit 0 = the set path and its title are printed, one per line, 1 = the manifest is
unreadable (a check that cannot run must go red), 3 = no set left.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CONTENT = Path("content")
MANIFEST = CONTENT / "ch4_publish.json"
HELD = {"held", "held_unwatched", "blocked"}
SERIES = re.compile(r"^ch4_solve_\d+$")
DEFAULT_TITLE = "แก้ปัญหาอย่างมีหลักฐาน 12 เรื่อง"
# A title per set: the daily rail used one fixed title for every set, so search saw
# the same headline every day for different content.
TITLES = {
    "ch4_solve_07": "วิทยาศาสตร์ในบ้าน 12 เรื่องที่พิสูจน์ได้ด้วยการทดลอง",
    "ch4_solve_08": "ของใช้ในบ้าน 12 อย่างที่วิทยาศาสตร์อธิบายได้",
}


def entries() -> list:
    d = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return d if isinstance(d, list) else (d.get("videos") or d.get("entries") or [])


def pick(sets: list, items: list) -> str | None:
    by_set: dict[str, list] = {}
    for e in items:
        c = e.get("content")
        if c:
            by_set.setdefault(c.rstrip("/"), []).append(e.get("state"))
    fresh = [s for s in sets if f"content/{s}" not in by_set]
    if fresh:
        return f"content/{fresh[0]}"
    held = [s for s in sets
            if by_set.get(f"content/{s}") and all(st in HELD for st in by_set[f"content/{s}"])]
    if held:
        return f"content/{held[0]}"
    return None


def main() -> int:
    try:
        items = entries()
    except Exception as e:
        print(f"cannot read {MANIFEST}: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    sets = sorted(p.name for p in CONTENT.iterdir() if p.is_dir() and SERIES.match(p.name))
    if not sets:
        print("no content/ch4_solve_* set exists", file=sys.stderr)
        return 3
    chosen = pick(sets, items)
    if not chosen:
        print(f"every set is live: {', '.join(sets)} — write content/ch4_solve_"
              f"{len(sets) + 1:02d} before the next build", file=sys.stderr)
        return 3
    print(chosen)
    print(TITLES.get(chosen.split("/", 1)[1], DEFAULT_TITLE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
