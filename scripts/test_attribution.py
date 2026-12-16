#!/usr/bin/env python3
"""Every image in a spec must reach the description with creator, licence and source.

    python3 scripts/test_attribution.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import attribution  # noqa: E402

SPEC = {"sections": [
    {"images": [
        {"title": "a.jpg", "license": "CC BY-SA 4.0",
         "artist": '<a href="//commons.wikimedia.org/wiki/User:Hzh">Hzh</a>',
         "page": "https://commons.wikimedia.org/wiki/File:A.jpg"},
        {"title": "a.jpg", "license": "CC BY-SA 4.0", "artist": "Hzh",
         "page": "https://commons.wikimedia.org/wiki/File:A.jpg"},
        {"title": "b.jpg", "license": "CC0", "artist": "",
         "page": "https://commons.wikimedia.org/wiki/File:B.jpg"}]},
    {"images": [
        {"title": "c.jpg", "license": "CC BY 2.0", "artist": "Photo &amp; Co",
         "page": "https://commons.wikimedia.org/wiki/File:C.jpg"}]},
]}


def check(label: str, cond: bool, detail: str = "") -> None:
    print(("ok   " if cond else "FAIL ") + label + ("" if cond else f"  [{detail}]"))
    if not cond:
        raise SystemExit(1)


def main() -> int:
    check("markup is stripped from the author", attribution.artist_name(
        '<a href="x">Hzh</a>') == "Hzh")
    check("entities are decoded", attribution.artist_name("Photo &amp; Co") == "Photo & Co")
    check("a missing author is named, not blank",
          attribution.artist_name("") == "ไม่ทราบผู้สร้าง")

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "spec.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(SPEC, fh)
        lines = attribution.credits_lines(SPEC)
        check("one line per distinct image", len(lines) == 3, str(len(lines)))
        check("licence and source travel with the author",
              all("CC" in l and "commons.wikimedia.org" in l for l in lines), str(lines))
        block = attribution.credits_block(path)
        check("the block names the source", "Wikimedia Commons" in block)
        check("every image keeps its own link",
              block.count("https://commons.wikimedia.org/wiki/") == 3, block)
        check("the author and licence are written once per author",
              block.count("Hzh") == 1 and block.count("Photo & Co") == 1, block)
        capped = attribution.credits_block(path, max_chars=120)
        check("a budget too small for the header returns nothing, never half a block",
              capped == "", capped)
    print("PASS test_attribution")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
