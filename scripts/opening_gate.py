#!/usr/bin/env python3
"""The first sentence decides whether there is a second one.

Measured 2026-12-03 on the same channel: the clip that held 47.6% of viewers opens with
seven words ("คืนนี้ถ้าคุณนอนไม่หลับ"), and the clip that held 26.3% opens with a
twenty-five-word sentence that only reaches its point at the end. A viewer decides before
the first sentence ends, so the length of that sentence is not style -- it is the whole
pitch.

Thai has no word spaces, so the unit here is characters with spaces removed. The two
long hooks in this repo are 76 and 95; the one that worked is 24.

    python3 scripts/opening_gate.py --spec content/standard/dharma_story_01.json
    python3 scripts/opening_gate.py --all
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

MAX_CHARS = 40

# Not refusals: a sentence that starts with a condition keeps the viewer waiting for the
# point, so it is worth saying out loud, but a writer may have a reason.
DELAYING_OPENERS = ("ถ้า", "เมื่อ", "เพราะ", "เนื่องจาก", "ในขณะที่")


def first_sentence(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    m = re.split(r"[.!?。\n]|(?<=ครับ)|(?<=ค่ะ)|(?<=นะ)(?=\s)", text, maxsplit=1)
    return m[0].strip()


def check(hook: str) -> tuple[bool, dict]:
    sent = first_sentence(hook)
    n = len(sent.replace(" ", ""))
    notes = []
    if not sent:
        return False, {"chars": 0, "sentence": "", "notes": ["the hook is empty"]}
    if n > MAX_CHARS:
        notes.append(f"the first sentence is {n} characters, the limit is {MAX_CHARS}")
    if sent.startswith(DELAYING_OPENERS):
        notes.append("it opens with a condition, so the point arrives late")
    if "คุณ" not in sent and "เธอ" not in sent:
        notes.append("it does not address the listener in the first sentence")
    refused = n > MAX_CHARS
    return not refused, {"chars": n, "sentence": sent, "notes": notes}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", nargs="*", default=[])
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    files = a.spec or (sorted(glob.glob("content/standard/*.json")) if a.all else [])
    if not files:
        sys.exit("name a spec or say --all")
    bad = 0
    for f in files:
        try:
            d = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"SKIP {os.path.basename(f)}: {exc}")
            continue
        # Both openings matter: the hook is what a viewer reads, the first narration
        # line is what they hear, and either one can lose them.
        for label, text in (("hook", d.get("hook")),
                            ("spoken", (d.get("narration") or [None])[0])):
            if not text:
                continue
            ok, info = check(text)
            print(f"{'OK  ' if ok else 'LONG'} {info['chars']:3d}  "
                  f"{os.path.basename(f):28} {label:6} {info['sentence'][:52]}")
            for note in info["notes"]:
                print(f"       - {note}")
            if not ok:
                bad += 1
    print(f"\n{bad} hook(s) too long")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
