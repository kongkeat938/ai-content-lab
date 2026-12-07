#!/usr/bin/env python3
"""Guard: every PCSEV piece keeps the five-step shape K asked for.

The channel's promise (K, 2026-12-06) is that each piece helps a viewer solve a
problem with a principle they can test themselves. A piece that drifts into a
plain fact ("the sky is blue because...") still sounds fine in a compilation and
would never be caught by a listen test, so the shape is checked here:

    P  a real question          -> "เคยสงสัยไหม"
    E  a home experiment        -> "ทดลอง"
    limit  what it cannot explain -> "ข้อจำกัด"
    close  what the viewer got  -> "วันนี้คุณได้"

Scope is content/ch4_solve_* only: those are the knowledge sets the AF rail
publishes. Other content dirs (dharma, genx, family-era) belong to other shapes
and are not judged by this rule.

Exit 0 = every piece has the shape. Exit 1 = at least one piece is missing a
step (the message names the file and the missing marker).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"

MARKERS = {
    "question": "เคยสงสัยไหม",
    "experiment": "ทดลอง",
    "limit": "ข้อจำกัด",
    "close": "วันนี้คุณได้",
}
THAI = set("กขฃคฅฆงจฉชซฌญฎฏฐฑฒณดตถทธนบปผฝพฟภมยรฤลฦวศษสหฬอฮ")


def missing(text: str) -> list[str]:
    return [name for name, mark in MARKERS.items() if mark not in text]


def check_dir(d: Path) -> list[str]:
    problems: list[str] = []
    pieces = sorted(d.glob("*.txt"))
    if not pieces:
        return [f"{d.name}: no .txt pieces"]
    for p in pieces:
        text = p.read_text(encoding="utf-8")
        miss = missing(text)
        if miss:
            problems.append(f"{d.name}/{p.name}: missing {', '.join(miss)}")
        if not (set(text) & THAI):
            problems.append(f"{d.name}/{p.name}: no Thai text")
        if len(text.strip()) < 200:
            problems.append(f"{d.name}/{p.name}: too short ({len(text.strip())} chars)")
    return problems


def self_test() -> None:
    good = ("เคยสงสัยไหมว่าทำไม\nทดลองเองได้ง่าย ๆ\nข้อจำกัดคือ\nวันนี้คุณได้เห็นแล้ว")
    assert missing(good) == [], "a complete piece must pass"
    for name, mark in MARKERS.items():
        assert name in missing(good.replace(mark, "x")), f"guard must fail without {name}"
    assert not (set("english only") & THAI)


def main() -> int:
    self_test()
    sets = sorted(p for p in CONTENT.glob("ch4_solve_*") if p.is_dir())
    if not sets:
        print("no content/ch4_solve_* sets to check", file=sys.stderr)
        return 1
    problems: list[str] = []
    total = 0
    for d in sets:
        total += len(list(d.glob("*.txt")))
        problems.extend(check_dir(d))
    for line in problems:
        print("FAIL " + line, file=sys.stderr)
    if problems:
        return 1
    print(f"OK: {total} PCSEV pieces across {len(sets)} sets keep the 5-step shape")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
