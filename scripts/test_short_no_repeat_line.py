#!/usr/bin/env python3
"""A Short may not say the same sentence twice.

The reviewer heard clip 114 say its CTA twice (2026-12-05): several vetted
scripts already end their `lines` with the CTA sentence, and spoken_sequence()
appended the CTA again. This guard fails on that shape, so the rule can refuse.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from make_short import spoken_sequence  # noqa: E402

POOLS = [
    "content/ch1_shorts/scripts.json",
    "content/ch2_shorts/scripts.json",
    "content/ch4_shorts/scripts.json",
]


def _items(path: str) -> list[dict]:
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        raw = json.load(fh)
    if isinstance(raw, dict):
        raw = raw.get("shorts") or []
    return [x for x in raw if isinstance(x, dict) and "lines" in x]


def _dupes(seq: list[str]) -> list[str]:
    norm = [" ".join(x.split()) for x in seq]
    return [x for x in set(norm) if norm.count(x) > 1]


def main() -> int:
    failures = []
    checked = 0
    for pool in POOLS:
        path = os.path.join(ROOT, pool)
        if not os.path.exists(path):
            continue
        for item in _items(pool):
            for mid in (False, True):
                checked += 1
                seq = spoken_sequence(item, cta_mid=mid)
                dup = _dupes(seq)
                if dup:
                    failures.append(f"{pool} {item.get('id')} cta_mid={mid}: {dup}")

    # the shape that broke it: lines already ending with the CTA
    trap = {"id": "trap", "hook": "hook", "lines": ["a", "b", "ติดตามช่อง"],
            "cta": "ติดตามช่อง"}
    for mid in (False, True):
        if _dupes(spoken_sequence(trap, cta_mid=mid)):
            failures.append(f"trap script still repeats its CTA (cta_mid={mid})")

    if failures:
        print("FAILED -- a Short repeats a sentence:\n  " + "\n  ".join(failures[:10]))
        return 1
    print(f"OK: {checked} spoken sequences, no repeated sentence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
