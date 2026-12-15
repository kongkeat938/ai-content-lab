#!/usr/bin/env python3
"""The cover measure must catch a same-picture pair and a near-black cover -- offline.

Measured 2026-12-15: the 8x8 luminance measure this tool first used reported "0 repeat
groups" on 224 dharma Shorts while a viewer saw the same dark poster everywhere (median
luma 28.8). A guard that cannot fail proves nothing, so each check here is built from
synthetic covers whose answer is known before the measure runs.
"""
from __future__ import annotations

import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import refresh_short_covers as R  # noqa: E402

ok = 0
bad = 0


def check(cond: bool, label: str) -> None:
    global ok, bad
    if cond:
        ok += 1
        print("ok  ", label)
    else:
        bad += 1
        print("FAIL", label)


def poster(bg: tuple[int, int, int], title: str, w: int = 360, h: int = 640) -> Image.Image:
    im = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(im)
    d.rectangle([20, 120, w - 20, 320], outline=(240, 200, 60), width=6)
    d.text((40, 160), title, fill=(245, 220, 120))
    return im


def check_verify_set() -> None:
    """A 200 from thumbnails.set is not proof: the live image must change."""
    import tempfile

    from PIL import Image, ImageDraw
    tmp = tempfile.mkdtemp()
    def mk(name, seed):
        im = Image.new("RGB", (1080, 1920), (30, 30, 40))
        d = ImageDraw.Draw(im)
        for i in range(60):
            x, y = (seed * 37 + i * 53) % 1080, (seed * 71 + i * 97) % 1920
            d.rectangle([x, y, x + 120, y + 90],
                        fill=((i * 40 + seed * 10) % 255, (i * 70) % 255, (i * 23 + 80) % 255))
        p = os.path.join(tmp, name)
        im.save(p)
        return p
    mine, other = mk("mine.jpg", 1), mk("other.jpg", 7)
    real = R.live_image
    try:
        R.live_image = lambda vid: Image.open(other).convert("RGB")
        check(not R.verify_set("x", mine, tries=2, wait=0),
              "a set that did not change the live cover is not called a fix")
        R.live_image = lambda vid: Image.open(mine).convert("RGB")
        check(R.verify_set("x", mine, tries=2, wait=0),
              "a set that did change the live cover verifies")
    finally:
        R.live_image = real


def main() -> int:
    a = poster((10, 12, 20), "AAAA")
    a2 = poster((10, 12, 20), "BBBB")          # same picture, different text
    b = poster((200, 210, 230), "CCCC")

    check(R.bg_sim(R.bg_sig(a), R.bg_sig(a)) > 0.999, "a cover matches itself")
    check(R.bg_sim(R.bg_sig(a), R.bg_sig(a2)) >= R.SAME_BG,
          "different text over one picture is still one picture")
    check(R.bg_sim(R.bg_sig(a), R.bg_sig(b)) < R.SAME_BG,
          "two different pictures are not one picture")

    bright1 = poster((120, 130, 150), "DDDD")
    bright2 = poster((120, 130, 150), "EEEE")   # same picture, different text, bright
    stripes = Image.new("RGB", (360, 640), (30, 30, 30))
    sd = ImageDraw.Draw(stripes)
    for x in range(0, 360, 40):
        sd.rectangle([x, 0, x + 20, 640], fill=(230, 225, 210))

    rows = [
        {"id": "d1", "title": "one", "posted_at": "2026-12-01"},
        {"id": "b1", "title": "two", "posted_at": "2026-12-02"},
        {"id": "b2", "title": "three", "posted_at": "2026-12-03"},
        {"id": "ok1", "title": "four", "posted_at": "2026-12-04"},
    ]
    covers = {"d1": a, "b1": bright1, "b2": bright2, "ok1": stripes}
    plan = R.plan(rows, covers)
    why = {t["id"]: t.get("why") for t in plan}
    check("dark" in (why["d1"] or ""), "a near-black cover is re-cut for being dark")
    check(why["b1"] is None, "the first bright cover of a group is kept")
    check((why["b2"] or "").startswith("same picture"),
          "the second member of a repeat group is re-cut")
    check(why["ok1"] is None, "a bright, distinct cover is kept")

    # The plan must not keep two covers that read as one picture, whatever the order.
    kept = [t["sig"] for t in plan if "sig" in t and t.get("why") is None]
    worst = max((R.bg_sim(x, y) for i, x in enumerate(kept) for y in kept[i + 1:]),
                default=0.0)
    check(worst < R.SAME_BG, f"no two kept covers are one picture (worst {worst:.3f})")

    check_verify_set()

    print()
    if bad:
        print(f"FAILED ({bad} failure(s))")
        return 1
    print(f"PASS: {ok} checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
