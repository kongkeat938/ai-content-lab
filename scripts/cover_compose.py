#!/usr/bin/env python3
"""Lay Thai cover text on an existing background, per channel, inside YouTube's safe zone.

Single owner: this module owns *text-on-background*. It does not draw art --
`gen_cover_image.py` generates the background (procedural/pollinations/commons) and
`make_cover_youtube.py` builds the PCSEV poster card with its own statue art. K's spec
(2026-12-29) is the layer in between: a cinematic still from the image generator, a
left-to-right dark gradient so Thai text always reads, and nothing under YouTube's
duration badge (bottom-right 220x100 of 1280x720).

Measured facts this encodes:
  * 1280x720 jpg under 2 MB is what the upload accepts without a re-encode.
  * the duration badge covers 220x100 at the bottom right, and the app crops ~60 px of
    the edges, so text lives inside a 60 px padding and off that corner.
  * genx reads as 4-6 words (white + one amber highlight), dharma as 3-5 words in warm
    cream: a sleep channel must not shout.

    python3 scripts/cover_compose.py --bg bg.jpg --channel dharma \
        --line "วางลงเถอะ" --line "คืนนี้พักใจ" --out coverA.jpg [--variant B]

Exit: 0 written, 2 usage/IO/font missing (BLIND), 3 refused (too many/short text).
"""
from __future__ import annotations

import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "assets", "fonts")

W, H = 1280, 720
PAD = 60
BADGE = (220, 100)          # bottom-right, drawn by YouTube over the cover
MAX_BYTES = 2 * 1024 * 1024

SPEC = {
    "genx": {"font": "Kanit-Bold.ttf", "size": 96, "max_words": 6,
             "fill": (255, 255, 255, 255), "accent": (245, 158, 11, 255)},
    "dharma": {"font": "Prompt-Bold.ttf", "size": 84, "max_words": 5,
               "fill": (254, 243, 199, 255), "accent": (253, 230, 138, 255)},
}


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = os.path.join(FONTS, name)
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    return ImageFont.truetype(path, size)


def fit_background(path: str) -> Image.Image:
    """Cover-crop to 16:9 -- the generator's aspect ratio is not guaranteed."""
    im = Image.open(path).convert("RGB")
    sw, sh = im.size
    scale = max(W / sw, H / sh)
    im = im.resize((max(W, int(sw * scale + 0.5)), max(H, int(sh * scale + 0.5))),
                   Image.LANCZOS)
    left = (im.width - W) // 2
    top = (im.height - H) // 2
    return im.crop((left, top, left + W, top + H))


def left_gradient(im: Image.Image, strong: float = 0.78) -> Image.Image:
    """Dark on the left, clear on the right: the text side stays readable on any still."""
    grad = Image.new("L", (W, 1))
    for x in range(W):
        t = x / (W - 1)
        v = strong * max(0.0, 1.0 - t / 0.62)      # fades out by ~62% of the width
        grad.putpixel((x, 0), int(255 * v))
    mask = grad.resize((W, H))
    shade = Image.new("RGB", (W, H), (0, 0, 0))
    return Image.composite(shade, im, mask)


def _wrap(draw: ImageDraw.ImageDraw, lines: list[str], f: ImageFont.FreeTypeFont,
          max_w: int) -> list[str]:
    out: list[str] = []
    for line in lines:
        words, cur = line.split(), ""
        for word in words:
            trial = f"{cur} {word}".strip()
            if draw.textlength(trial, font=f) <= max_w or not cur:
                cur = trial
            else:
                out.append(cur)
                cur = word
        if cur:
            out.append(cur)
    return out


def compose(bg: str, channel: str, lines: list[str], out: str,
            variant: str = "A", highlight: str = "") -> str:
    spec = SPEC[channel]
    words = sum(len(line.split()) for line in lines)
    if words > spec["max_words"]:
        raise ValueError(f"{words} words, {channel} allows {spec['max_words']}")
    if not any(line.strip() for line in lines):
        raise ValueError("no text to draw")

    im = left_gradient(fit_background(bg), 0.78 if variant == "A" else 0.60)
    if variant == "B":
        im = im.filter(ImageFilter.GaussianBlur(0.4))   # softer, text sits lower-contrast

    d = ImageDraw.Draw(im)
    f = _font(spec["font"], spec["size"])
    # Text box: inside the padding, left of the badge column, above the lower padding.
    max_w = W - 2 * PAD - BADGE[0] - 40
    rows = _wrap(d, lines, f, max_w)
    line_h = int(spec["size"] * 1.28)
    top = (H - line_h * len(rows)) // 2 if variant == "A" else H - PAD - line_h * len(rows)
    for i, row in enumerate(rows):
        fill = spec["accent"] if highlight and highlight in row else spec["fill"]
        y = top + i * line_h
        d.text((PAD + 4, y + 5), row, font=f, fill=(0, 0, 0, 200))       # shadow
        d.text((PAD, y), row, font=f, fill=fill,
               stroke_width=3, stroke_fill=(0, 0, 0, 215))              # Thai stays legible
    im.save(out, "JPEG", quality=90, optimize=True)
    if os.path.getsize(out) > MAX_BYTES:
        im.save(out, "JPEG", quality=78, optimize=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bg", required=True)
    ap.add_argument("--channel", required=True, choices=sorted(SPEC))
    ap.add_argument("--line", action="append", default=[], help="repeatable text line")
    ap.add_argument("--out", required=True)
    ap.add_argument("--variant", default="A", choices=["A", "B"])
    ap.add_argument("--highlight", default="", help="substring drawn in the accent colour")
    a = ap.parse_args()
    try:
        compose(a.bg, a.channel, a.line, a.out, a.variant, a.highlight)
    except FileNotFoundError as exc:
        print(f"BLIND: font or background missing: {exc}")
        return 2
    except OSError as exc:
        print(f"BLIND: cannot read/write: {exc}")
        return 2
    except ValueError as exc:
        print(f"REFUSED: {exc}")
        return 3
    print(f"wrote {a.out} ({os.path.getsize(a.out) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
