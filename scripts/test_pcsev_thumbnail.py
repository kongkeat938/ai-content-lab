#!/usr/bin/env python3
"""The cover must not put anything under YouTube's duration badge, and the test must prove it bites.

The diff runs on the in-memory image, not the saved JPEG: a JPEG has lossy noise, so comparing a
file against the source would report differences everywhere and prove nothing. The mutation case
replaces `layout` with one that puts the ring inside the badge corner and requires the check to fail
-- a check that cannot fail is not a check.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from PIL import Image, ImageChops
except ImportError:
    print("SKIP: Pillow not installed -- the thumbnail cases cannot run")
    raise SystemExit(0)

import af_pcsev_thumbnail as T  # noqa: E402


def synthetic_bg(path: str) -> str:
    """A textured 1920x1080 frame, built here so no asset is needed.

    Texture matters: a flat gradient survives UnsharpMask unchanged, so a style-B test on a smooth
    fixture exercises nothing. The real mural photo is what exposed this (2026-12-29) -- the
    sharpened panel differs everywhere, and only a detailed fixture can tell a filter apart from a
    drawing. The noise is deterministic so the test cannot flake.
    """
    img = Image.new("RGB", (1920, 1080))
    px = img.load()
    seed = 12345
    for y in range(1080):
        for x in range(1920):
            seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
            n = (seed >> 16) % 40
            px[x, y] = ((x // 6 + n) % 256, (y // 6 + n) % 256, (120 + n) % 256)
    img.save(path, quality=95)
    return path


def test_safe_zone_pixel_diff() -> int:
    d = tempfile.mkdtemp()
    bg = synthetic_bg(os.path.join(d, "bg.jpg"))
    ref = T.render(bg, "", draw_text=False, draw_ring=False, draw_overlay=False)
    full = T.render(bg, "ซ่อนอะไรไว้ตรงนี้ ทำไมช่างวาดแบบนี้", highlight_word="ซ่อน")
    ok_zone, why = T.safe_zone_clean(ref, full)
    # and the check must be able to see the drawing it is supposed to see, outside the corner
    drawn = ImageChops.difference(ref.crop((0, 0, 500, 400)),
                                  full.crop((0, 0, 500, 400))).getbbox() is not None
    ok = ok_zone and drawn
    print(("ok   " if ok else "FAIL ") + f"safe zone clean={ok_zone} ({why}), text drawn={drawn}")
    return 0 if ok else 1


def test_safe_zone_style_b_wide() -> int:
    """Style B has no ring, but the sharpened panel and the text panel must still stay out."""
    d = tempfile.mkdtemp()
    bg = synthetic_bg(os.path.join(d, "bg.jpg"))
    ref = T.render(bg, "", style="wide", draw_text=False, draw_ring=False, draw_overlay=False)
    wide = T.render(bg, "ทำไมป่าเหมือนกันทุกห้อง", style="wide", draw_ring=False,
                    highlight_word="ทำไม")
    ok_zone, why = T.safe_zone_clean(ref, wide)
    drawn = ImageChops.difference(ref.crop((0, 0, 500, 400)),
                                  wide.crop((0, 0, 500, 400))).getbbox() is not None
    ok = ok_zone and drawn
    print(("ok   " if ok else "FAIL ") + f"style B safe zone clean={ok_zone} ({why}), "
                                        f"text drawn={drawn}")
    return 0 if ok else 1


def test_auto_avoidance() -> int:
    """A focus at the very corner would put the ring under the badge; layout must move it out."""
    sx0, sy0, _, _ = T.SAFE
    cases = [(0.95, 0.95), (1.0, 1.0), (0.85, 0.9)]
    bad = []
    for fx, fy in cases:
        geo = T.layout((fx, fy))
        r = geo["ring_r"]
        if geo["cx"] + r > sx0 and geo["cy"] + r > sy0:
            bad.append((fx, fy, geo["cx"], geo["cy"]))
    ok = not bad
    print(("ok   " if ok else "FAIL ") + f"ring kept out of the badge corner for {len(cases)} corner "
                                        f"focus points{'' if ok else ' -- ' + str(bad)}")
    return 0 if ok else 1


def test_output_spec_and_font() -> int:
    d = tempfile.mkdtemp()
    bg = synthetic_bg(os.path.join(d, "bg.jpg"))
    r = T.compose_both(bg, "ทำไมไม่มีเงา", os.path.join(d, "out"), (0.72, 0.48), "ทำไมไม่มีเงา")
    files = [r["a"], r["b"]]
    sizes_ok = all(f["size"] == (1280, 720) for f in files)
    bytes_ok = all(f["bytes"] < 2 * 1024 * 1024 for f in files)
    real = all(Image.open(f["out"]).size == (1280, 720) for f in files)
    font_bad = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                            "af_pcsev_thumbnail.py"),
                               "--image", bg, "--text", "ทดสอบ", "--out-dir", os.path.join(d, "x"),
                               "--font", "/nonexistent/font.ttf"], capture_output=True, text=True)
    font_guard = font_bad.returncode == 2 and "font not found" in font_bad.stderr
    ok = sizes_ok and bytes_ok and real and font_guard
    print(("ok   " if ok else "FAIL ") + f"2 covers 1280x720, {[f['bytes'] // 1024 for f in files]} KB, "
                                        f"bad font exits {font_bad.returncode}")
    return 0 if ok else 1


def test_mutation_guard_bites() -> int:
    """Break the layout on purpose: the safe-zone check must fail. Restore it afterwards."""
    d = tempfile.mkdtemp()
    bg = synthetic_bg(os.path.join(d, "bg.jpg"))
    ref = T.render(bg, "", draw_text=False, draw_ring=False, draw_overlay=False)
    original = T.layout

    def broken(focus, ring_r=46):
        geo = dict(original(focus, ring_r))
        geo["cx"], geo["cy"] = 1170, 670  # dead centre of the badge corner
        return geo

    try:
        T.layout = broken
        rendered = T.render(bg, "ทดสอบการล้ำเส้น", focus=(0.5, 0.5))
        ok_zone, why = T.safe_zone_clean(ref, rendered)
    finally:
        T.layout = original

    restored_ok, _ = T.safe_zone_clean(ref, T.render(bg, "ทดสอบการล้ำเส้น", focus=(0.5, 0.5)))
    ok = (not ok_zone) and restored_ok
    print(("ok   " if ok else "FAIL ") + f"mutated layout detected={not ok_zone} "
                                        f"({why if not ok_zone else 'guard did not bite'}), "
                                        f"restored clean={restored_ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    bad = 0
    bad += test_safe_zone_pixel_diff()
    bad += test_safe_zone_style_b_wide()
    bad += test_auto_avoidance()
    bad += test_output_spec_and_font()
    bad += test_mutation_guard_bites()
    sys.exit(1 if bad else 0)
