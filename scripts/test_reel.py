#!/usr/bin/env python3
"""Guard the real-footage renderer (make_reel.py).

K, 2026-12-05: "the picture is the same cover every time, Shorts too". The fix is
one real b-roll shot per spoken line, recorded in a ledger so no two clips share a
shot. Those rules are the ones that can silently rot, so they are asserted here
against synthetic hits -- no network, no ffmpeg encode:

  * every channel theme has enough searches to fill a clip;
  * `pick_shot` skips a shot already used (by id) and a shot whose title repeats;
  * `pick_shot` returns None when everything is spent, so the caller falls back
    to stills instead of failing the build;
  * the ledger round-trips and writes atomically;
  * the vertical chain keeps the shot at 4:5, not a 9:16 blow-up (the soft look
    the owner rejected);
  * a long Thai caption is wrapped, not clipped.

    python3 scripts/test_reel.py     # exit 0 = the rules hold
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetch_broll as fb  # noqa: E402
import make_reel as MR  # noqa: E402


def fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    sys.exit(1)


def hit(vid: str, title: str) -> dict:
    return {"id": vid, "base_filename": f"coverr-{vid}", "title": title,
            "max_height": 1080, "duration": "10.0", "is_premium": False,
            "is_vertical": False, "is_ai_generated": False}


def main() -> int:
    for theme in ("dharma", "genx", "kongkeat"):
        q = MR.THEMES.get(theme)
        if not q or len(q) < 5:
            fail(f"theme {theme} needs >=5 searches, has {q}")

    tmp = tempfile.mkdtemp(prefix="reel_test_")
    pool = [hit("a", "Rain window"), hit("b", "Rain window"),
            hit("c", "Rain on leaves"), hit("d", "Scrabble tiles")]
    searched = {"n": 0}

    def fake_search(query: str, page_size: int = 24):
        searched["n"] += 1
        return [dict(h) for h in pool]

    def fake_download(h, dst, quality="1080p", min_luma=0.0):
        with open(dst, "wb") as fh:
            fh.write(b"\0")
        return True

    real_search, real_download = fb.search, fb.download
    fb.search, fb.download = fake_search, fake_download
    try:
        got = MR.pick_shot(["rain"], set(), tmp, 0)
        if not got or got[1]["id"] != "a":
            fail("first pick should be the first unused hit")

        # Same title on the next hit must be skipped, not returned.
        got = MR.pick_shot(["rain"], {"a"}, tmp, 1, {"rain window"})
        if not got or got[1]["id"] != "c":
            fail(f"title de-dup failed: got {got and got[1]['id']}")

        # A hit about a different subject is never used, even when it is the only
        # one left (the Scrabble cover, 2026-12-05).
        got = MR.pick_shot(["rain"], {"a", "b", "c"}, tmp, 3)
        if got is not None:
            fail("an off-subject hit was used")

        # Everything spent -> None (the caller must fall back, not crash).
        got = MR.pick_shot(["rain"], {"a", "b", "c"}, tmp, 2)
        if got is not None:
            fail("a spent pool must return None")

        if searched["n"] == 0:
            fail("pick_shot never searched")
    finally:
        fb.search, fb.download = real_search, real_download

    led_path = os.path.join(tmp, "ledger.json")
    MR.save_ledger(led_path, {"used": {"coverr-a": "short_01"}})
    back = MR.load_ledger(led_path)
    if back.get("used") != {"coverr-a": "short_01"}:
        fail(f"ledger round-trip lost data: {back}")
    if os.path.exists(led_path + ".part"):
        fail("ledger left a .part file behind")

    chain = MR.vertical_chain(1080, 1920, 120.0)
    band = int(1080 * 5 / 4)
    if f"[fg0]scale=1080:{band}" not in chain:
        fail(f"vertical foreground is no longer the 4:5 band (expected {band}px)")
    if "[fg0]scale=1080:1920" in chain:
        fail("vertical foreground fell back to a full 9:16 crop (soft)")

    cap = os.path.join(tmp, "cap.png")
    long_line = ("เพื่อนครึ่งหนึ่งในชีวิตตอนนี้ ไม่ได้อยากเห็นเราได้ดีกว่า "
                 "และบางคนก็ไม่ได้อยู่เพื่อเรา")
    MR.caption_png(long_line, cap, 1080, 1920, vertical=True)
    from PIL import Image
    im = Image.open(cap)
    if im.size != (1080, 1920):
        fail(f"caption canvas is {im.size}, expected 1080x1920")
    alpha = im.getchannel("A")
    if alpha.getbbox() is None:
        fail("caption drew nothing")

    # Measured 2026-12-12: this renderer broke Thai between characters and dropped
    # every line past the third, so a shipped Short read "อธิบายค / วามรู้สึก".
    import thai_text  # noqa: E402
    MARK_BEFORE = thai_text.MARK_BEFORE
    for text in (long_line,
                 "คุณไม่ต้องหาเหตุผลมาอธิบายความรู้สึกตัวเอง",
                 "บางวันเราแค่อ่อนแอโดยไม่มีสาเหตุชัดเจน แต่สังคมกลับบอกให้เราต้องเข้มแข็งตลอดเวลา"):
        lay = MR.caption_layout(text, 1080, 1920, vertical=True)
        flat = "".join(lay["lines"]).replace(" ", "")
        if flat != text.replace(" ", ""):
            fail(f"caption dropped text: {text!r} -> {lay['lines']!r}")
        if lay["box_w"] > 1080 or lay["left"] < 0:
            fail(f"caption plate is wider than the frame: {lay['box_w']}px")
        if lay["left"] + lay["pad"] + lay["inset"] + lay["widest"] > 1080:
            fail("caption text runs past the frame edge")
        for line in lay["lines"]:
            if line[:1] in MARK_BEFORE:
                fail(f"caption line starts with a mark: {line!r}")
        # A character wrap splits "ความ" into "ค|วาม"; the break must fall between
        # words, which is the difference between this renderer and a broken one.
        bounds, acc = set(), 0
        for w in thai_text.words(text):
            acc += len(w)
            bounds.add(acc)
        acc = 0
        for line in lay["lines"][:-1]:
            acc += len(line)
            if acc not in bounds:
                fail(f"caption broke inside a Thai word at {acc}: {lay['lines']!r}")
    print("test_reel: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
