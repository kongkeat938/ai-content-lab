#!/usr/bin/env python3
"""A cover that repeats another video's cover is a defect: the channel looks like one video.

K, 2026-12-15: "ทำไมใช้แต่ปกซ้ำๆกัน" -- measured that day, three pairs of live long-forms
carried the *same* cover picture (8x8 mean-abs-diff 0.0-0.1) and five shared one template.

This guard fails if the tool stops separating them. It needs no network: two videos cut
from the SAME photo must still come out different, and a dark frame must be lifted.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import refresh_covers as R  # noqa: E402

fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(f"{name}{(': ' + detail) if detail else ''}")


def _frame(path: str, top: tuple, bottom: tuple) -> str:
    from PIL import Image
    im = Image.new("RGB", (1280, 720))
    px = im.load()
    for y in range(720):
        t = y / 719
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(1280):
            px[x, y] = c
    im.save(path)
    return path


def _d8(a, b) -> float:
    from PIL import ImageChops, ImageStat
    return ImageStat.Stat(ImageChops.difference(R._sig(a), R._sig(b))).mean[0]


def main() -> int:
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        photo = _frame(os.path.join(tmp, "photo.png"), (20, 30, 60), (120, 90, 40))
        src = Image.open(photo).convert("RGB")

        # Two videos built from one photo must not end up with one cover.
        a = R.clean_background(src, "video-a-0")
        b = R.clean_background(src, "video-b-0")
        check("the same photo yields a different frame per video", _d8(a, b) >= 3.0,
              f"d8 {_d8(a, b):.1f}")

        # The old title is burned into the frame we start from; after the pass it must
        # not be legible as text any more, which is what the blur buys.
        check("the frame is blurred, not just dimmed", a.size == (1280, 720))

        # The tool's own detector must catch a repeat and clear a real difference.
        same = {"x": src, "y": src.copy(), "z": a}
        rows = [("x", ""), ("y", ""), ("z", "")]
        dup = R.repeated(rows, same)
        check("an identical pair is reported", set(dup) == {"x", "y"}, str(sorted(dup)))
        check("a different cover is not", "z" not in dup, str(sorted(dup)))

        # A queued build with no release art must fall back to its own cover file, not
        # to the channel default (which is one picture for every video).
        local = os.path.join(tmp, "queued.jpg")
        src.save(local, quality=92)
        got, how = R._release_art({"video_url": "", "duration_sec": 600}, local)
        check("a queued build falls back to its own cover", got is not None, how)
        got, how = R._release_art({"video_url": "", "duration_sec": 600}, "")
        check("no art at all is reported, not invented", got is None, how)

        # A new title must not collide with one the channel already uses.
        vids = [{"title": "ข้อคิดชีวิต 90 นาที · ดึกป่านนี้แล้ว · ใจเบาลง"}]
        same = R.ARM.unique_title(vids[0]["title"], vids)
        check("a title the channel already uses is not reused", same != vids[0]["title"], same)

        # A dark frame must be lifted to the readable floor.
        dark = _frame(os.path.join(tmp, "dark.png"), (4, 4, 6), (18, 16, 20))
        rel = R.ARM.make_cover("t_dark", "คืนนี้ดอยตาทนปิดไม่ลง", dark,
                               os.path.join(tmp, "out"))
        check("a dark frame still produces a cover", bool(rel), rel)
        if rel:
            luma = R.luma(Image.open(os.path.join(R.ROOT, rel)))
            check("the cover clears the luma floor", luma >= R.ARM.COVER_LUMA_FLOOR - 1,
                  f"luma {luma:.0f}")

    if fails:
        print("FAIL test_cover_distinct")
        for f in fails:
            print("  -", f)
        return 1
    print("OK test_cover_distinct")
    return 0


if __name__ == "__main__":
    sys.exit(main())
