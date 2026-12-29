#!/usr/bin/env python3
"""A Thai caption must not cut a word in half, and the font must be the one in the repo.

Measured 2026-12-29: the first version wrapped on character clusters, so "อ่านไม่ออก" became
"า" at the end of one line and "นไม่ออก" at the start of the next -- the failure a Thai reader sees
before they read the words. Without pythainlp the module now refuses to cut at all.
"""
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_thai_subtitles as T  # noqa: E402

LONG = ("ถ้าคุณเคยยืนดูจิตรกรรมรามเกียรติ์ที่วัดพระแก้ว แล้วรู้สึกว่าภาพแน่นไปหมด "
        "อ่านไม่ออกว่าตัวไหนคือใคร เรื่องราวตรงไหนเกิดก่อนกัน และทำไมช่างจึงวาดป่าเหมือนกันทุกห้อง")
COMBINING = T.COMBINING


def test_thai_wrap_no_broken_words() -> int:
    bad = 0
    ok = T.tokenizer_available()
    print(("ok   " if ok else "FAIL ") + "pythainlp is installed (word breaks are real words)")
    bad += 0 if ok else 1

    cues = T.wrap(LONG)
    lines = [l for c in cues for l in c]
    too_long = [l for l in lines if len(l) > T.MAX_LINE_CHARS]
    floating = [l for l in lines if l and l[0] in COMBINING]
    two = all(len(c) <= T.MAX_LINES for c in cues)
    joined = "".join(lines)
    whole = "อ่านไม่ออก" in joined
    ok = not too_long and not floating and two and whole and len(cues) >= 2
    print(("ok   " if ok else "FAIL ") + f"{len(LONG)} chars -> {len(cues)} cues, lines "
                                        f"{[len(l) for l in lines]}, no line starts with a mark, "
                                        f"'อ่านไม่ออก' intact={whole}")
    bad += 0 if ok else 1
    return bad


def test_ass_has_valid_timestamps_and_style() -> int:
    cues = [(0.0, 3.0, LONG[:60]), (3.0, 6.5, "บรรทัดที่สองของซับไตเติล")]
    text = T.ass(cues)
    style = [l for l in text.splitlines() if l.startswith("Style:")][0]
    dialogues = [l for l in text.splitlines() if l.startswith("Dialogue:")]
    times = [(l.split(",")[1], l.split(",")[2]) for l in dialogues]
    ok = ("[V4+ Styles]" in text and "Kanit" in style and "BorderStyle" not in style
          and ",3,3,0,2,60,60,60,1" in style and len(dialogues) >= 2
          and all(t[0] < t[1] for t in times) and "&H80000000" in style)
    print(("ok   " if ok else "FAIL ") + f"ass: {len(dialogues)} dialogues, Kanit, "
                                        f"BorderStyle=3 box, MarginV=60, Start<End")
    return 0 if ok else 1


def test_burn_subtitles_ffmpeg_succeeds() -> int:
    if not T._which("ffmpeg"):
        print("SKIP no ffmpeg on this box")
        return 0
    d = tempfile.mkdtemp()
    clip = os.path.join(d, "c.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=640x360:rate=24:duration=3", "-pix_fmt", "yuv420p", clip],
                   check=True, stdin=subprocess.DEVNULL)
    assf = os.path.join(d, "s.ass")
    open(assf, "w", encoding="utf-8").write(T.ass([(0.0, 3.0, "ทดสอบซับไตเติลภาษาไทย")]))
    out = os.path.join(d, "o.mp4")
    t0 = time.time()
    T.burn(clip, assf, out, fonts_dir="assets/fonts")
    el = time.time() - t0
    ok = os.path.exists(out) and os.path.getsize(out) > 1000
    print(("ok   " if ok else "FAIL ") + f"burn-in ran on a 3 s clip in {el:.1f} s "
                                        f"({os.path.getsize(out) // 1024} KB)")
    return 0 if ok else 1


def test_burn_overhead() -> int:
    """The number the pipeline needs: how much a full-length burn-in costs on top of the render."""
    if not T._which("ffmpeg"):
        print("SKIP no ffmpeg on this box")
        return 0
    d = tempfile.mkdtemp()
    clip = os.path.join(d, "c.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=1920x1080:rate=24:duration=6", "-pix_fmt", "yuv420p", clip],
                   check=True, stdin=subprocess.DEVNULL)
    assf = os.path.join(d, "s.ass")
    open(assf, "w", encoding="utf-8").write(T.ass([(0.0, 6.0, "วัดเวลาเพิ่มจากการฝังซับไตเติล")]))
    t0 = time.time()
    T.burn(clip, assf, os.path.join(d, "o.mp4"), fonts_dir="assets/fonts")
    el = time.time() - t0
    print(f"     overhead: {el:.1f} s to burn 6 s of 1080p ({el / 6:.2f}x realtime) "
          f"-> a 10 min episode adds ~{el / 6 * 10:.1f} min")
    return 0 if el < 60 else 1


if __name__ == "__main__":
    bad = 0
    bad += test_thai_wrap_no_broken_words()
    bad += test_ass_has_valid_timestamps_and_style()
    bad += test_burn_subtitles_ffmpeg_succeeds()
    bad += test_burn_overhead()
    sys.exit(1 if bad else 0)
