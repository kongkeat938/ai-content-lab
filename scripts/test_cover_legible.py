#!/usr/bin/env python3
"""A cover must be readable at phone size, and it must not be a black rectangle.

Measured live 2026-12-15: dharma's newest long-form cover was a near-black frame with
the full 80-character title set in three small lines, next to an older cover built on a
lit candle photo. The thumbnail is the only thing a viewer sees before deciding.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import add_release_to_manifest as M  # noqa: E402

fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(f"{name}{(': ' + detail) if detail else ''}")


def main() -> int:
    try:
        from PIL import Image, ImageStat
    except Exception:  # noqa: BLE001
        print("SKIP: Pillow is not installed")
        return 0

    # 1. The cover carries the hook, not the whole title.
    full = "ธรรมะก่อนนอน 90 นาที · นอนไม่หลับใช่ไหม · หลับลึกถึงเช้า"
    line = M.cover_line(full)
    check("cover text is short", len(line) <= M.COVER_TEXT_MAX, f"{len(line)} chars: {line!r}")
    check("cover text is the hook", "นอนไม่หลับ" in line, line)
    check("cover text drops the brand", not line.startswith("ธรรมะก่อนนอน"), line)
    legacy = M.cover_line("ธรรมะก่อนนอน 90 นาที หลับลึกถึงเช้า ปล่อยวางความเครียดทั้งวัน จิตสงบ · ฉบับที่ 2")
    check("an edition number is never the cover", "ฉบับที่" not in legacy, legacy)

    # 2. A dark frame is lifted to a visible level; a bright one is left alone.
    dark = Image.new("RGB", (1280, 720), (8, 10, 14))
    before = ImageStat.Stat(dark.convert("L")).mean[0]
    lifted, after = M.ensure_legible(dark)
    check("a dark cover is lifted to the floor", after >= M.COVER_LUMA_FLOOR,
          f"{before:.0f} -> {after:.0f} (floor {M.COVER_LUMA_FLOOR})")
    bright = Image.new("RGB", (1280, 720), (140, 130, 120))
    same, _ = M.ensure_legible(bright)
    check("a bright cover is not altered", same is bright)

    # 3. End to end: make_cover on a dark source writes a legible file.
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "src.jpg")
        Image.new("RGB", (1600, 900), (10, 12, 16)).save(src, quality=92)
        old_root = M.ROOT
        M.ROOT = tmp
        try:
            rel = M.make_cover("k1", full, src, "thumbs")
        finally:
            M.ROOT = old_root
        path = os.path.join(tmp, rel) if rel else ""
        check("make_cover wrote a file", bool(rel) and os.path.exists(path), rel or "(nothing)")
        if path and os.path.exists(path):
            im = Image.open(path)
            check("cover is 1280x720", im.size == (1280, 720), str(im.size))
            luma = ImageStat.Stat(im.convert("L")).mean[0]
            check("cover is legible", luma >= M.COVER_LUMA_FLOOR, f"mean luma {luma:.0f}")

    # 4. A pale mural must not swallow the title. Measured 2026-12-15 on ramakien_05:
    # white text on Wat Phra Kaew's pale paving vanished at phone size, so story_cover
    # now lays a near-opaque band under the words.
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "pale.jpg")
        Image.new("RGB", (1600, 900), (186, 178, 168)).save(src, quality=92)
        M.story_cover("k2", "รามเกียรติ์: กวางทองตัวเดียวที่จุดสงครามทั้งเรื่อง", src, tmp)
        path = os.path.join(tmp, "k2.jpg")
        check("story_cover wrote a file", os.path.exists(path), path)
        if os.path.exists(path):
            im = Image.open(path)
            band = ImageStat.Stat(im.convert("L").crop((40, 520, 1240, 710))).mean[0]
            check("title band stays dark on a pale mural", band <= 110, f"band luma {band:.0f}")

    for f in fails:
        print("FAIL", f)
    print("OK test_cover_legible" if not fails else "FAILED test_cover_legible")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
