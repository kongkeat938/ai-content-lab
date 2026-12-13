"""A YouTube thumbnail that earns the click.

`make_poster` is a calm cinema card: dark, letterboxed, the whole title in frame.
That is right inside the video and wrong as a thumbnail -- at 128 px wide the
full title (with its date) wrapped into "-06", and every video's card shared one
composition. This draws the 1280x720 face instead: one short promise, a bright
badge, a motif, and a palette/layout/motif keyed to the title, so no two uploads
look alike.

Usage:
    python make_thumb.py <art.jpg> <out.jpg> --title "..." [--subtitle "..."]
"""
import argparse
import hashlib
import math
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(os.path.dirname(HERE), "assets", "fonts")

W, H = 1280, 720
SS = 2  # draw at 2x and downscale, so Thai strokes stay crisp

# (top, bottom, accent, badge_fill, badge_ink, headline_ink)
PALETTES = [
    ((14, 22, 48), (30, 96, 128), (255, 198, 0), (255, 255, 255), (14, 16, 24), (255, 255, 255)),
    ((52, 16, 60), (126, 42, 96), (0, 226, 200), (255, 255, 255), (16, 8, 20), (255, 255, 255)),
    ((8, 44, 36), (42, 128, 92), (255, 122, 78), (255, 255, 255), (8, 22, 18), (255, 255, 255)),
    ((46, 32, 8), (148, 104, 20), (96, 204, 255), (255, 255, 255), (24, 18, 8), (255, 255, 255)),
    ((18, 18, 20), (78, 78, 88), (255, 214, 70), (255, 255, 255), (12, 12, 14), (255, 255, 255)),
]


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def _seed(title: str, extra: str = "") -> int:
    return int(hashlib.md5(f"{title}|{extra}".encode("utf-8")).hexdigest()[:8], 16)


def _headline(title: str) -> str:
    """The promise, not the label: drop the date and the "30 min / 12 pieces" meta."""
    t = re.sub(r"\d{4}-\d{2}-\d{2}", " ", title)
    t = re.sub(r"\d+\s*นาที", " ", t)
    t = re.sub(r"\d+\s*เรื่อง", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" -·|")
    return t or title.strip()


def _count(title: str) -> str:
    m = re.search(r"(\d+)\s*เรื่อง", title)
    return f"{m.group(1)} เรื่อง" if m else ""


def _wrap(text: str, font: ImageFont.FreeTypeFont, draw: ImageDraw.ImageDraw,
          max_w: float, max_lines: int = 2) -> list[str]:
    """Greedy Thai word wrap (pythainlp when present, cluster-safe fallback)."""
    try:
        from pythainlp.tokenize import word_tokenize
        words = word_tokenize(text, keep_whitespace=True)
    except Exception:  # noqa: BLE001 - a missing dictionary must not stop a thumbnail
        words = list(text)
    lines, cur = [], ""
    for w in words:
        cand = (cur + w).strip()
        if cur and draw.textlength(cand, font=font) > max_w:
            lines.append(cur.strip())
            cur = w
            if len(lines) >= max_lines:
                return lines
        else:
            cur = cur + w
    if cur.strip() and len(lines) < max_lines:
        lines.append(cur.strip())
    return lines


def _fit_headline(text: str, draw: ImageDraw.ImageDraw, max_w: float,
                  max_lines: int, start: int, floor: int):
    """Shrink the headline until every word fits; never drop the promise."""
    size = start
    while size >= floor:
        f = _font("Kanit-Bold.ttf", size)
        lines = _wrap(text, f, draw, max_w, max_lines)
        if "".join(lines).replace(" ", "") == text.replace(" ", ""):
            return f, lines
        size = int(size * 0.9)
    return _font("Kanit-Bold.ttf", floor), _wrap(text, _font("Kanit-Bold.ttf", floor), draw,
                                                 max_w, max_lines)


def _gradient(w: int, h: int, top, bottom) -> Image.Image:
    a = Image.new("RGB", (1, h))
    px = a.load()
    for y in range(h):
        k = y / max(1, h - 1)
        px[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3))
    return a.resize((w, h), Image.BILINEAR)


def _glow(w: int, h: int, cx: float, cy: float, r: float, color) -> Image.Image:
    layer = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    return layer.filter(ImageFilter.GaussianBlur(r * 0.35))


def _bulb(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color) -> None:
    """A lightbulb: glass, filament, screw base, rays -- the "idea" motif."""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    # neck + base
    d.rounded_rectangle([cx - r * 0.34, cy + r * 0.72, cx + r * 0.34, cy + r * 1.12],
                        radius=r * 0.10, fill=color)
    d.rectangle([cx - r * 0.26, cy + r * 1.12, cx + r * 0.26, cy + r * 1.22], fill=color)
    # filament, in the background colour so it reads as glass
    bg = (12, 14, 22)
    d.line([(cx - r * 0.30, cy - r * 0.10), (cx, cy + r * 0.28), (cx + r * 0.30, cy - r * 0.10)],
           fill=bg, width=max(3, int(r * 0.10)), joint="curve")
    for ang in range(0, 360, 60):
        a = math.radians(ang)
        d.line([(cx + math.cos(a) * r * 1.35, cy + math.sin(a) * r * 1.35),
                (cx + math.cos(a) * r * 1.62, cy + math.sin(a) * r * 1.62)],
               fill=color, width=max(3, int(r * 0.10)))


def _number(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, label: str, color) -> None:
    # The label can be "12 เรื่อง", not just "12": at a fixed 1.7r it ran off the
    # canvas (seen 2026-12-12), so it shrinks until it fits the motif box.
    size = int(r * 1.7)
    while size > int(r * 0.8) and d.textlength(
            label, font=_font("Kanit-Bold.ttf", size)) > r * 2.2:
        size = int(size * 0.85)
    f = _font("Kanit-Bold.ttf", size)
    d.text((cx, cy), label, font=f, fill=color, anchor="mm",
           stroke_width=max(3, int(r * 0.06)), stroke_fill=(10, 10, 14))


def _arrow(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color) -> None:
    d.polygon([(cx - r, cy + r * 0.55), (cx, cy - r * 0.75), (cx + r, cy + r * 0.55),
               (cx + r * 0.45, cy + r * 0.55), (cx + r * 0.45, cy + r), (cx - r * 0.45, cy + r),
               (cx - r * 0.45, cy + r * 0.55)], fill=color)


def build(art: str, out: str, title: str, subtitle: str = "", seed: int | None = None) -> dict:
    s = _seed(title, subtitle) if seed is None else seed
    pal = PALETTES[s % len(PALETTES)]
    top, bottom, accent, badge_fill, badge_ink, ink = pal

    w, h = W * SS, H * SS
    im = _gradient(w, h, top, bottom)
    # one big off-centre glow, placed by the seed, so the light differs per video
    gx = w * (0.28 if (s >> 1) & 1 else 0.72)
    gy = h * (0.30 if (s >> 2) & 1 else 0.66)
    im = Image.composite(_glow(w, h, gx, gy, w * 0.42, accent), im, _glow_mask(w, h, gx, gy, w * 0.42))
    d = ImageDraw.Draw(im, "RGBA")

    # a diagonal accent band behind the text side
    text_left = bool((s >> 3) & 1)
    band_x = 0 if text_left else int(w * 0.42)
    d.polygon([(band_x, 0), (band_x + int(w * 0.58), 0),
               (band_x + int(w * 0.50), h), (band_x - int(w * 0.08), h)],
              fill=(10, 12, 18, 150))

    # motif on the side opposite the text
    mr = w * 0.13
    mcx = w * 0.78 if text_left else w * 0.22
    mcy = h * 0.50
    motif = ("bulb", "number", "arrow")[s % 3]
    if motif == "bulb":
        _bulb(d, mcx, mcy, mr, accent)
    elif motif == "number":
        _number(d, mcx, mcy, mr, _count(title) or "?", accent)
    else:
        _arrow(d, mcx, mcy, mr, accent)

    # The text column must end before the right edge: at 0.50 + 0.54 the headline,
    # the badge and the subtitle all ran past 100% and were cut off (seen on
    # oicmSkEwYSE, 2026-12-12: "12 เรื่อ..." and half the promise).
    cw = w * 0.46
    tx = w * (0.07 if text_left else 0.47)

    # headline
    f_title, lines = _fit_headline(_headline(title), d, cw, 2,
                                   int(w * 0.082), int(w * 0.052))
    ty = h * 0.40 - (len(lines) - 1) * f_title.size * 0.55
    for i, ln in enumerate(lines):
        d.text((tx, ty + i * f_title.size * 1.02), ln, font=f_title, fill=ink,
               anchor="lm", stroke_width=max(4, int(w * 0.006)), stroke_fill=(8, 9, 12))

    # badge at the top of the text side
    label = _count(title) or "ทดลองเองได้"
    f_badge = _font("Kanit-SemiBold.ttf", int(w * 0.042))
    bw = d.textlength(label, font=f_badge) + w * 0.05
    bh = f_badge.size * 1.7
    bx = tx if text_left else tx + cw - bw
    by = h * 0.08
    d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=bh / 2, fill=badge_fill)
    d.text((bx + bw / 2, by + bh / 2), label, font=f_badge, fill=badge_ink, anchor="mm")

    # subtitle at the bottom of the text side
    if subtitle:
        f_sub = _font("Kanit-Regular.ttf", int(w * 0.030))
        sub_lines = _wrap(subtitle, f_sub, d, cw, 2)
        for i, ln in enumerate(reversed(sub_lines)):
            d.text((tx, h * 0.90 - i * f_sub.size * 1.3), ln, font=f_sub,
                   fill=(235, 232, 226), anchor="lm")

    im = im.resize((W, H), Image.LANCZOS)
    # film grain, so the flat gradient does not look like a slide
    noise = Image.effect_noise((W, H), 10).convert("L")
    im = Image.composite(Image.new("RGB", (W, H), (255, 255, 255)), im,
                         noise.point(lambda v: 14 if v > 208 else 0))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    im.save(out, quality=90, subsampling=1)
    return {"palette": s % len(PALETTES), "layout": "left" if text_left else "right",
            "motif": motif, "headline": _headline(title), "lines": lines}


def _glow_mask(w: int, h: int, cx: float, cy: float, r: float) -> Image.Image:
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m.filter(ImageFilter.GaussianBlur(r * 0.45))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out")
    ap.add_argument("--art", default="", help="optional source art (unused texture)")
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    print(build(a.art, a.out, a.title, a.subtitle, a.seed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
