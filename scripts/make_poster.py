"""Cinematic poster / title-card generator.

Turns a free photo into a movie-poster-style background card: heavy vignette,
teal-orange grade, letterbox bars, and a Thai display title with an English
subtitle. Layouts are indexed so consecutive cards never look the same.

Usage:
    python make_poster.py <image> <out.jpg> --title "..." --subtitle "..." \
        --layout 3 --text "chapter line"
"""
import argparse
import math
import hashlib
import os
import unicodedata
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(os.path.dirname(HERE), "assets", "fonts")

# 1920x1080 keeps the encode fast; the poster look comes from grading + layout,
# not from resolution.
W, H = 1920, 1080
BAR = 108  # letterbox bar height, poster "cinema" cue


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = os.path.join(FONTS, name)
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    return ImageFont.truetype(path, size)


def cover(im: Image.Image, w: int, h: int) -> Image.Image:
    """Scale-and-crop to exactly w x h (like CSS object-fit: cover)."""
    r = max(w / im.width, h / im.height)
    im = im.resize((max(w, int(im.width * r)), max(h, int(im.height * r))), Image.LANCZOS)
    left = (im.width - w) // 2
    top = int((im.height - h) * 0.42)  # bias slightly above centre
    return im.crop((left, top, left + w, top + h))


def grade(im: Image.Image) -> Image.Image:
    """Teal-orange cinematic grade: cool the shadows, warm the highlights.

    Saturation is raised (not lowered) because the vignette and the shadow
    crush both drain colour; reference posters sit around 0.30-0.60.

    Vectorised with numpy (already a declared dependency): the previous
    per-pixel Python loop cost 0.43 s for one 1920x1080 poster, and the rails
    build one per chapter.
    """
    im = ImageEnhance.Color(im).enhance(1.35)
    im = ImageEnhance.Contrast(im).enhance(1.10)
    a = np.asarray(im, dtype=np.float32)
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]) / 255.0
    shift = (lum - 0.5)[..., None]
    # shadows -> teal, highlights -> orange
    a[..., 0] += shift[..., 0] * 22
    a[..., 2] -= shift[..., 0] * 22
    a[..., 1] += shift[..., 0] * 3
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


@lru_cache(maxsize=8)
def _vignette_mask(w: int, h: int, strength: float) -> Image.Image:
    """The radial mask for one size, built once and reused across posters.

    The docstring below used to claim it was reused; it was not, and a rail builds
    one poster per chapter at the same size, so the same mask was rebuilt each
    time (0.23 s of the 0.53 s per card, measured 2026-11-19).
    """
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    cx, cy = w / 2, h / 2
    maxd = math.hypot(cx, cy)
    step = 6
    for y in range(0, h, step):
        for x in range(0, w, step):
            dist = math.hypot(x - cx, y - cy) / maxd
            v = int(255 * min(1.0, max(0.0, (dist - 0.30) / 0.70)) * strength)
            d.rectangle([x, y, x + step, y + step], fill=v)
    return mask.filter(ImageFilter.GaussianBlur(60))


def vignette(im: Image.Image, strength: float = 0.85) -> Image.Image:
    """Radial darkening, built once per size and reused as a mask."""
    mask = _vignette_mask(im.width, im.height, strength)
    dark = Image.new("RGB", im.size, (0, 0, 0))
    return Image.composite(dark, im, mask)


def scrim(im: Image.Image, top: int, bottom: int, pad: int = 46,
          fill: int = 150) -> Image.Image:
    """A soft dark band behind the text block, so text never sits on a highlight.

    Measured 2026-11-19 by the vision grader on 4 of 10 published clips: Thai
    text over a candle flame was unreadable ("ข้อความทับซ้อนกับแสงเทียน", scored
    5/10 twice). A stroke alone cannot fix that -- a bright, busy background
    needs the text lifted off it, which is what the reference posters do.
    """
    layer = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(layer)
    d.rectangle([0, max(0, top - pad), im.width, min(im.height, bottom + pad)], fill=fill)
    layer = layer.filter(ImageFilter.GaussianBlur(48))
    return Image.composite(Image.new("RGB", im.size, (8, 7, 6)), im, layer)


def draw_text(d: ImageDraw.ImageDraw, xy, text, f, fill, anchor="la",
              shadow=True, shadow_off=(3, 3), stroke=0, stroke_fill=None):
    x, y = xy
    if shadow:
        d.text((x + shadow_off[0], y + shadow_off[1]), text, font=f,
               fill=(0, 0, 0), anchor=anchor,
               stroke_width=stroke, stroke_fill=(0, 0, 0))
    d.text((x, y), text, font=f, fill=fill, anchor=anchor,
           stroke_width=stroke, stroke_fill=stroke_fill)


# Layouts: (title anchor, title size, subtitle size, rule y, block side)
LAYOUTS = [
    ("mm", 132, 44, 0.62, "center"),
    ("lm", 118, 40, 0.58, "left"),
    ("rm", 118, 40, 0.58, "right"),
    ("mm", 156, 50, 0.70, "center"),
    ("lm", 104, 36, 0.52, "left"),
    ("rm", 104, 36, 0.52, "right"),
    ("mm", 176, 54, 0.50, "center"),
    ("lm", 128, 42, 0.72, "left"),
]

# Text is wrapped and shrunk to stay inside this margin. Measured 2026-11-12: a
# single-line title at 176px is 5862px wide against a 1920px frame, so a long title
# ran off both edges -- the real rails pass short titles ("ปรัชญาชีวิต"), so it never
# bit, but nothing stopped it. The same blind spot the Shorts captions had.
SAFE = 130            # min margin from either frame edge, px
TITLE_MAX_LINES = 3
SUB_MAX_LINES = 2


# K, 2026-12-06: covers looked alike. Every cover used the same gold rule and
# whatever layout the caller happened to pass, so two different stories read as
# one channel template. Both are now derived from the title, which makes two
# titles differ without anyone remembering to vary them.
ACCENTS = [
    (212, 175, 95),   # gold, the original
    (232, 196, 140),  # warm sand
    (176, 148, 196),  # dusk violet
    (140, 186, 176),  # river green
    (222, 152, 120),  # clay
    (150, 176, 214),  # night blue
]


def variant_for(title: str) -> tuple[int, tuple]:
    """(layout index, accent) for a title -- stable, but different per title."""
    h = hashlib.sha256(title.strip().encode("utf-8")).digest()
    return h[0] % len(LAYOUTS), ACCENTS[h[1] % len(ACCENTS)]


def _halign(side: str) -> str:
    return {"left": "l", "center": "m", "right": "r"}[side]


# Thai vowels that are written BEFORE the consonant they belong to. They must
# never end a line: "โดยไม่ต้องแบกโ" / "ลก" reads as "โลก" split in half. Measured
# 2026-11-19: 276 of the real poster/hook titles in content/ broke this way under
# a plain character wrap, at the sizes the rails actually use.
LEADING_VOWELS = set("เแโใไ")
# Characters that cannot begin a line because they hang off the one before it:
# the following vowels, the repeat mark, and every combining mark (tone marks,
# vowel signs above/below). Measured on the same sweep: after fixing only the
# leading vowels, "ว่" / "าเรา" appeared -- า is a following vowel, not a mark.
NO_LINE_START = set("ะาำๅๆ")


def _starts_a_cluster(ch: str) -> bool:
    """True if `ch` may legally begin a line."""
    if not ch:
        return True
    if unicodedata.category(ch[0]) in ("Mn", "Mc", "Me"):
        return False
    return ch[0] not in NO_LINE_START


def _words(text: str) -> list[str]:
    """Thai words, so a line never breaks inside one.

    Measured 2026-12-05 on the scheduled dharma cover: the cluster wrap cut
    "ปล่อยวางความเครียด" into "ความเครี / ยดกังวล", and the cover read as a typo.
    pythainlp knows the words; without it a paragraph is one token and the cluster
    fallback still keeps marks with their consonant.
    """
    try:
        from pythainlp.tokenize import word_tokenize
        return word_tokenize(text, keep_whitespace=True)
    except Exception:  # noqa: BLE001 - no dictionary must not stop a poster
        return [text]


def _cluster_lines(d: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont,
                   max_w: float) -> list[str]:
    """Greedy character wrap that breaks only between Thai clusters.

    Thai has no word spaces, so wrapping on characters is right -- but a break is
    only legal between *clusters*. A line may not end with a leading vowel, and the
    next line may not start with a mark or a following vowel; when it would, the
    last cluster moves down instead. Used for a single word wider than the frame.
    """
    if not text:
        return []
    lines: list[str] = []
    cur = ""
    for ch in text:
        if not cur or d.textlength(cur + ch, font=f) <= max_w:
            cur += ch
        else:
            keep = cur
            while keep and (keep[-1] in LEADING_VOWELS or not _starts_a_cluster(ch)):
                ch = keep[-1] + ch
                keep = keep[:-1]
            if keep:
                lines.append(keep)
                cur = ch
            else:
                lines.append(cur)
                cur = ch
    if cur or not lines:
        lines.append(cur)
    return lines


def wrap_lines(d: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont,
               max_w: float) -> list[str]:
    """Wrap on Thai word boundaries, never inside a word.

    A word that cannot fit on a line of its own is split between clusters, which is
    the only break that keeps every glyph legal.
    """
    if not text:
        return []
    lines: list[str] = []
    for para in text.split("\n"):
        cur = ""
        for tok in _words(para):
            if not cur and tok.isspace():
                continue
            if not cur:
                if d.textlength(tok, font=f) <= max_w:
                    cur = tok
                else:
                    seg = _cluster_lines(d, tok, f, max_w)
                    lines.extend(seg[:-1])
                    cur = seg[-1]
                continue
            if d.textlength(cur + tok, font=f) <= max_w:
                cur += tok
                continue
            lines.append(cur)
            cur = "" if tok.isspace() else tok
            if cur and d.textlength(cur, font=f) > max_w:
                seg = _cluster_lines(d, cur, f, max_w)
                lines.extend(seg[:-1])
                cur = seg[-1]
        if cur:
            lines.append(cur)
    return lines or [""]


def fit_text(d: ImageDraw.ImageDraw, text: str, name: str, size: int,
             max_w: float, max_lines: int, floor: int):
    """Shrink the font until the text wraps into at most `max_lines` lines."""
    s = size
    f = font(name, s)
    lines = wrap_lines(d, text, f, max_w)
    while s > floor and len(lines) > max_lines:
        s -= 4
        f = font(name, s)
        lines = wrap_lines(d, text, f, max_w)
    return f, s, lines


def text_layout(title: str, subtitle: str, layout: int, chapter: str = "",
                scale: float = 1.0) -> dict:
    """Wrapped lines + block geometry for a poster, shared with the guard.

    One source of truth: build() draws exactly this, and the guard measures exactly
    this, so a title that would overflow is caught before it ships.

    `scale` renders the same card on a bigger canvas with every size multiplied, so
    a 4K video gets native text instead of a 1080p card blown up 2x.
    """
    _anchor, tsize, ssize, rule_y, side = LAYOUTS[layout % len(LAYOUTS)]
    w, h, safe = W * scale, H * scale, SAFE * scale
    max_w = w - 2 * safe
    d = ImageDraw.Draw(Image.new("L", (int(w), int(h))))
    ft, ts, tlines = fit_text(d, title, "Kanit-Bold.ttf", int(tsize * scale), max_w,
                              TITLE_MAX_LINES, int(60 * scale))
    fs, ss, slines = fit_text(d, subtitle, "Prompt-Regular.ttf", int(ssize * scale),
                              max_w, SUB_MAX_LINES, int(24 * scale))
    if chapter:
        fc, cs, clines = fit_text(d, chapter, "Kanit-Regular.ttf", int(30 * scale),
                                  max_w, 1, int(20 * scale))
    else:
        fc, cs, clines = None, 0, []
    t_lh = int(ts * 1.22)
    s_lh = int(ss * 1.35)
    # 16px read as cramped under a 156px title (vision grader, 2026-11-19:
    # "ตำแหน่งอยู่ชิดกับหัวข้อมากเกินไป"); the gap scales with the title size.
    gap = max(int(28 * scale), int(ts * 0.26))
    block_h = t_lh * len(tlines) + (gap + s_lh * len(slines) if slines else 0)
    center_y = int(h * rule_y)
    top = center_y - block_h // 2
    x = w // 2 if side == "center" else (safe if side == "left" else w - safe)
    return {"side": side, "halign": _halign(side), "x": x, "max_w": max_w,
            "w": w, "h": h, "safe": safe, "scale": scale,
            "title_lines": tlines, "title_font": ft, "title_size": ts, "title_lh": t_lh,
            "sub_lines": slines, "sub_font": fs, "sub_size": ss, "sub_lh": s_lh,
            "chapter_lines": clines, "chapter_font": fc, "chapter_size": cs,
            "center_y": center_y, "block_h": block_h, "top": top, "bottom": top + block_h,
            "gap": gap}


def build(image_path: str, out: str, title: str, subtitle: str,
          layout: int, chapter: str = "", index: str = "",
          scale: float = 1.0, require_native: bool = False) -> None:
    try:
        src = Image.open(image_path)
        src.load()
    except (OSError, ValueError) as exc:
        # A corrupt or non-image source is a content problem, and the rails call
        # this per chapter: name the file instead of dying inside Pillow.
        raise SystemExit(f"make_poster: cannot read {image_path}: {exc}") from exc

    auto_layout, accent = variant_for(title)
    if layout < 0:
        layout = auto_layout
    lay = text_layout(title, subtitle, layout, chapter, scale)
    w, h = int(lay["w"]), int(lay["h"])
    # K's rule (2026-11-23): true 4K only, no upscaling. A 1280x720 still blown up
    # to a 3840x2160 card is exactly that, and it is invisible until the bitrate
    # gate refuses the finished 90-minute build (measured 2026-12-12: 29 KB
    # pollinations stills, 2210 kbps, refused after 3.5 h of encoding). Refuse the
    # still here instead, before a single frame is drawn.
    if require_native and (src.width < w or src.height < h):
        raise SystemExit(
            f"make_poster: source {os.path.basename(image_path)} is "
            f"{src.width}x{src.height}, the card is {w}x{h} -- that is an upscale; "
            f"fetch or draw the art at the card's own size")
    bar = int(BAR * scale)
    s = scale

    im = cover(src.convert("RGB"), w, h)
    im = grade(im)
    im = vignette(im)

    x, ha = lay["x"], lay["halign"]
    f_idx = font("Kanit-Bold.ttf", int(34 * s))

    im = scrim(im, lay["top"], lay["bottom"])
    d = ImageDraw.Draw(im, "RGBA")

    # letterbox bars
    d.rectangle([0, 0, w, bar], fill=(0, 0, 0))
    d.rectangle([0, h - bar, w, h], fill=(0, 0, 0))

    # short rule above the title block
    ry = lay["top"] - int(34 * s)
    if ha == "m":
        d.line([(x - 90 * s, ry), (x + 90 * s, ry)], fill=accent + (220,), width=int(3 * s))
    elif ha == "l":
        d.line([(x, ry), (x + 180 * s, ry)], fill=accent + (220,), width=int(3 * s))
    else:
        d.line([(x - 180 * s, ry), (x, ry)], fill=accent + (220,), width=int(3 * s))

    ty = lay["top"]
    for i, ln in enumerate(lay["title_lines"]):
        draw_text(d, (x, ty + i * lay["title_lh"] + lay["title_lh"] // 2), ln,
                  lay["title_font"], (247, 243, 236), anchor=f"{ha}m",
                  stroke=int(2 * s), stroke_fill=(10, 8, 6))
    sy = ty + lay["title_lh"] * len(lay["title_lines"]) + lay["gap"]
    for i, ln in enumerate(lay["sub_lines"]):
        draw_text(d, (x, sy + i * lay["sub_lh"] + lay["sub_lh"] // 2), ln,
                  lay["sub_font"], (198, 190, 178), anchor=f"{ha}m")

    if lay["chapter_lines"]:
        # Grey on busy art was unreadable at 4K and the reviewer refused the clip
        # for it (2026-12-27: "ข้อความภาษาไทยตัดขาดและล้นเฟรม อ่านไม่ออก"). A dark
        # plate plus a stroke keeps the line legible over any backdrop.
        cy = h - bar - int(44 * s)
        for ln in lay["chapter_lines"]:
            box = d.textbbox((x, cy), ln, font=lay["chapter_font"], anchor=f"{ha}m")
            pad = int(12 * s)
            d.rectangle([box[0] - pad, box[1] - pad // 2,
                         box[2] + pad, box[3] + pad // 2], fill=(0, 0, 0, 130))
            draw_text(d, (x, cy), ln, lay["chapter_font"], (238, 234, 226),
                      anchor=f"{ha}m", stroke=int(2 * s), stroke_fill=(10, 8, 6))

    if index:
        d.text((w - int(60 * s), int(34 * s)), index, font=f_idx, fill=accent, anchor="ra")

    # subtle film grain so flat photos do not look like plain slides
    noise = Image.effect_noise((w, h), 12).convert("L")
    im = Image.composite(Image.new("RGB", (w, h), (255, 255, 255)), im,
                         noise.point(lambda v: 18 if v > 200 else 0))

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    im.save(out, quality=92, subsampling=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("out")
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--chapter", default="")
    ap.add_argument("--index", default="")
    ap.add_argument("--layout", type=int, default=0)
    a = ap.parse_args()
    build(a.image, a.out, a.title, a.subtitle, a.layout, a.chapter, a.index)
    print(f"poster -> {a.out}")


if __name__ == "__main__":
    main()
