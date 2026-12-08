"""The cover gate must refuse a repeat and allow a genuinely new picture."""
from __future__ import annotations

import os
import sys
import tempfile

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import thumb_gate  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def make(path: str, bg: tuple, bars: int, hue: int = 0) -> str:
    im = Image.new("RGB", (1280, 720), bg)
    d = ImageDraw.Draw(im)
    for i in range(bars):
        x = 60 + i * 70
        d.rectangle([x, 120, x + 46, 620], fill=(hue, 90 + i * 7, 255 - i * 9))
    im.save(path)
    return path


def main() -> int:
    tmp = tempfile.mkdtemp()
    a = make(os.path.join(tmp, "a.jpg"), (18, 22, 34), 6, 200)
    a_copy = make(os.path.join(tmp, "a_copy.jpg"), (18, 22, 34), 6, 200)
    b = make(os.path.join(tmp, "b.jpg"), (60, 30, 24), 3, 30)
    c = make(os.path.join(tmp, "c.jpg"), (10, 40, 30), 9, 120)

    ledger = os.path.join(tmp, "ledger.json")
    entries = [{"hash": thumb_gate.dhash(a), "channel": "genx", "video": "a1JLXA2_u2k", "image": "a.jpg"}]

    ok, why = thumb_gate.check(a_copy, "genx", entries)
    check(not ok, f"an identical cover is refused ({why[:40]}...)")
    ok, why = thumb_gate.check(b, "dharma", entries)
    check(ok, "a different cover passes, even on the other channel")
    ok, why = thumb_gate.check(c, "genx", entries)
    check(ok, "a third cover passes")

    thumb_gate.save(entries, ledger)
    thumb_gate.save(entries + [{"hash": thumb_gate.dhash(b), "channel": "dharma", "video": "x", "image": "b.jpg"}], ledger)
    check(len(thumb_gate.load(ledger)) == 2, "the ledger round-trips through disk")

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)})")
        return 1
    print("PASS: a repeated cover cannot ship")
    return 0


if __name__ == "__main__":
    sys.exit(main())
