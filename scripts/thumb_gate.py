"""Refuse a thumbnail that looks like one we already have.

K, 2026-12-08: "เข้าไปดูภาพซ้ำกันทั้งนั้น". Measured on the live channels: three
genx 90-minute videos share one cover (dHash distance 0), and 35 pairs of recent
covers sit within distance 8 -- including pairs across the two channels. Nothing
in the rail compared a new cover with the ones already published, so the same
picture could ship again and again.

This gate keeps a ledger of every cover we have used and refuses a new one that
is too close to any of them. It is the picture half of the no-repeat rule; the
script and music halves live in their own ledgers.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "..", "content", "thumb_ledger.json")
NEAR = 6          # dHash bits; 0 = identical, 64 = unrelated


def dhash(path: str, n: int = 8) -> str:
    im = Image.open(path).convert("L").resize((n + 1, n), Image.LANCZOS)
    px = list(im.getdata())
    bits = 0
    for r in range(n):
        row = r * (n + 1)
        for c in range(n):
            bits = (bits << 1) | (px[row + c] < px[row + c + 1])
    return f"{bits:016x}"


def distance(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def load(path: str = LEDGER) -> list:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def save(entries: list, path: str = LEDGER) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def check(image: str, channel: str, entries: list, near: int = NEAR) -> tuple[bool, str]:
    """(ok, reason). A cover is compared with every channel, not only its own."""
    h = dhash(image)
    for e in entries:
        d = distance(h, e["hash"])
        if d <= near:
            return False, (f"{os.path.basename(image)} is d={d} from {e.get('video') or e.get('image')}"
                           f" ({e.get('channel')}) -- too close to reuse")
    return True, ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check")
    ap.add_argument("--record")
    ap.add_argument("--channel", default="")
    ap.add_argument("--video", default="")
    ap.add_argument("--ledger", default=LEDGER)
    a = ap.parse_args()
    entries = load(a.ledger)

    if a.check:
        ok, why = check(a.check, a.channel, entries)
        if not ok:
            print(f"REFUSED: {why}")
            return 1
        print(f"ok: {os.path.basename(a.check)} is new")
        return 0

    if a.record:
        h = dhash(a.record)
        entries = [e for e in entries if e["hash"] != h]
        entries.append({"hash": h, "channel": a.channel, "video": a.video,
                        "image": os.path.basename(a.record)})
        save(entries, a.ledger)
        print(f"recorded {h} ({len(entries)} covers)")
        return 0

    print(f"{len(entries)} covers in the ledger", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
