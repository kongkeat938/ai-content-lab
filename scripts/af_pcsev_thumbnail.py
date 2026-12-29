#!/usr/bin/env python3
"""A thumbnail built from the real photograph: dark text panel left, the mystery ringed on the right.

Two things decide whether a cover earns a click, and neither is the picture:
  * the text must be short enough to read at feed size -- the title is not the cover;
  * nothing may sit in YouTube's bottom-right corner (220x100 px), where the duration badge lands.

So the layout is fixed geometry (left 45% text on a gradient, right 55% crop on the focus point),
and the safe zone is enforced by construction: the text box and the ring are placed, then checked
against the reserved rectangle, and the ring is nudged out of it. `test_pcsev_thumbnail.py` proves
that with a pixel diff, and mutates the guard to prove the diff actually bites.

    python3 scripts/af_pcsev_thumbnail.py --image mural.jpg --text "ซ่อนอะไรไว้ตรงนี้" \
        --highlight-word ซ่อน --focus-x 0.72 --focus-y 0.48 --out-dir /tmp/thumbs
"""
from __future__ import annotations

import argparse
import os
import sys

W, H = 1280, 720
QUALITY = 90
MAX_BYTES = 2 * 1024 * 1024
PAD = 60
SAFE = (W - 220, H - 100, W, H)  # x0, y0, x1, y1 -- the duration badge lands here
TEXT_PANEL = 0.45
GOLD = (245, 158, 11)
WHITE = (255, 255, 255)
FONT_FILE = "assets/fonts/Kanit-Bold.ttf"
TEXT_SIZE = 76
MAX_CHARS = 14
MAX_LINES = 2


def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageFilter  # noqa: F401
        return Image, ImageDraw, ImageFont, ImageFilter
    except Exception as e:  # a bare runner must not crash the pipeline
        print(f"2: Pillow is required for thumbnails ({e})", file=sys.stderr)
        raise SystemExit(2)


def _font(size: int, font_path: str = FONT_FILE):
    _, _, ImageFont, _ = _pil()
    if not os.path.exists(font_path):
        print(f"2: font not found: {font_path}", file=sys.stderr)
        raise SystemExit(2)
    return ImageFont.truetype(font_path, size)


def _wrap(text: str, max_chars: int = MAX_CHARS, max_lines: int = MAX_LINES) -> list[str]:
    """Word-safe wrapping: the subtitle module already owns Thai word breaks."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import af_thai_subtitles as subs
    cues = subs.wrap(text, max_chars, max_lines)
    return cues[0] if cues else []


def layout(focus: tuple[float, float], ring_r: int = 46) -> dict:
    """Panels and the ring centre, with the ring pushed out of the reserved corner."""
    right_x = int(W * TEXT_PANEL)
    panel_w = W - right_x
    cx = right_x + int(min(max(focus[0], 0.0), 1.0) * panel_w)
    cy = int(min(max(focus[1], 0.0), 1.0) * H)
    sx0, sy0, _, _ = SAFE
    # the ring is a drawing, so it is what has to clear the badge, not the text
    if cx + ring_r > sx0 and cy + ring_r > sy0:
        cy = sy0 - ring_r - 8
        if cx + ring_r > sx0:
            cx = sx0 - ring_r - 8
    cx = max(right_x + ring_r + 8, min(W - ring_r - 8, cx))
    cy = max(ring_r + 8, min(H - ring_r - 8, cy))
    return {"right_x": right_x, "panel_w": panel_w, "cx": cx, "cy": cy, "ring_r": ring_r,
            "text_box": (PAD, PAD, right_x - PAD // 2, H - PAD)}


def _crop_panel(image, focus: tuple[float, float], box_w: int) -> "object":
    Image, _, _, _ = _pil()
    src_w, src_h = image.size
    scale = H / src_h
    new_w = max(int(src_w * scale), box_w)
    resized = image.resize((new_w, H), Image.LANCZOS)
    cx = int(min(max(focus[0], 0.0), 1.0) * new_w)
    left = max(0, min(new_w - box_w, cx - box_w // 2))
    return resized.crop((left, 0, left + box_w, H))


def render(image_path: str, text: str, focus: tuple[float, float] = (0.5, 0.5),
           highlight_word: str = "", style: str = "spotlight", font_path: str = FONT_FILE,
           text_size: int = TEXT_SIZE, draw_text: bool = True, draw_ring: bool = True,
           draw_overlay: bool = True):
    """The composed image, before JPEG. `draw_*` off is the reference the safe-zone diff uses.

    Comparing in memory matters: a saved JPEG has lossy noise, so a pixel diff against the source
    would report differences everywhere and the check would prove nothing.
    """
    Image, ImageDraw, _, ImageFilter = _pil()
    base = Image.open(image_path).convert("RGB")
    geo = layout(focus)
    canvas = Image.new("RGB", (W, H), (0, 0, 0))
    panel = _crop_panel(base, focus, geo["panel_w"])
    if style == "wide":
        panel = panel.filter(ImageFilter.UnsharpMask(radius=2, percent=140, threshold=3))
    canvas.paste(panel, (geo["right_x"], 0))

    if draw_overlay:
        grad = Image.new("L", (geo["right_x"] + 40, 1))
        for x in range(grad.width):
            grad.putpixel((x, 0), int(255 * max(0.0, 0.88 * (1 - x / grad.width))))
        mask = grad.resize((geo["right_x"] + 40, H))
        canvas.paste(Image.new("RGB", mask.size, (0, 0, 0)), (0, 0), mask)

    if draw_ring:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([geo["cx"] - geo["ring_r"], geo["cy"] - geo["ring_r"],
                    geo["cx"] + geo["ring_r"], geo["cy"] + geo["ring_r"]],
                   outline=GOLD + (160,), width=10)
        canvas.paste(canvas.filter(ImageFilter.GaussianBlur(0)), (0, 0))
        canvas = Image.alpha_composite(canvas.convert("RGBA"), glow).convert("RGB")
        d2 = ImageDraw.Draw(canvas)
        d2.ellipse([geo["cx"] - geo["ring_r"], geo["cy"] - geo["ring_r"],
                    geo["cx"] + geo["ring_r"], geo["cy"] + geo["ring_r"]],
                   outline=GOLD, width=7)

    if draw_text and text.strip():
        font = _font(text_size, font_path)
        lines = _wrap(text)
        tx0, ty0, tx1, ty1 = geo["text_box"]
        y = ty0 + 40
        for line in lines:
            x = tx0
            for word in line.split():
                colour = GOLD if highlight_word and word == highlight_word else WHITE
                d = ImageDraw.Draw(canvas)
                d.text((x + 3, y + 3), word, font=font, fill=(0, 0, 0))
                d.text((x, y), word, font=font, fill=colour)
                x += int(font.getlength(word + " "))
            y += int(text_size * 1.25)

    return canvas


def safe_zone_clean(reference, rendered) -> tuple[bool, str]:
    """Nothing may be drawn in YouTube's badge corner. Returns (ok, why)."""
    Image, _, _, _ = _pil()
    from PIL import ImageChops
    if rendered.size != (W, H):
        return False, f"size {rendered.size} != {(W, H)}"
    box = SAFE
    diff = ImageChops.difference(reference.convert("RGB").crop(box),
                                rendered.convert("RGB").crop(box))
    bbox = diff.getbbox()
    return (bbox is None), (f"Safe zone {SAFE[2] - SAFE[0]}x{SAFE[3] - SAFE[1]} violated at "
                            f"relative bbox {bbox}")


def compose(image_path: str, text: str, out_path: str, focus: tuple[float, float] = (0.5, 0.5),
            highlight_word: str = "", style: str = "spotlight", font_path: str = FONT_FILE,
            text_size: int = TEXT_SIZE, draw_text: bool = True, draw_ring: bool = True,
            draw_overlay: bool = True) -> dict:
    canvas = render(image_path, text, focus, highlight_word, style, font_path, text_size,
                    draw_text, draw_ring, draw_overlay)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    canvas.save(out_path, "JPEG", quality=QUALITY, optimize=True)
    geo = layout(focus)
    return {"out": out_path, "size": canvas.size, "bytes": os.path.getsize(out_path),
            "layout": geo, "lines": _wrap(text)}


def compose_both(image_path: str, text: str, out_dir: str, focus=(0.5, 0.5),
                 highlight_word: str = "", font_path: str = FONT_FILE) -> dict:
    """The two covers YouTube's Test & Compare wants: a focused ring and a wide contrast frame."""
    a = compose(image_path, text, os.path.join(out_dir, "thumb_a_spotlight.jpg"), focus,
                highlight_word, "spotlight", font_path)
    b = compose(image_path, text, os.path.join(out_dir, "thumb_b_wide.jpg"), (0.5, 0.5),
                highlight_word, "wide", font_path, draw_ring=False)
    return {"a": a, "b": b}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--text", required=True, help="3-5 words; the title is not the cover")
    ap.add_argument("--highlight-word", default="")
    ap.add_argument("--focus-x", type=float, default=0.5)
    ap.add_argument("--focus-y", type=float, default=0.5)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--font", default=FONT_FILE)
    a = ap.parse_args(argv)
    r = compose_both(a.image, a.text, a.out_dir, (a.focus_x, a.focus_y), a.highlight_word, a.font)
    for k in ("a", "b"):
        v = r[k]
        print(f"{k}: {v['out']} {v['size'][0]}x{v['size'][1]} {v['bytes'] // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
