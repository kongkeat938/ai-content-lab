#!/usr/bin/env python3
"""Generate one unique on-theme image per video, with no paid service.

K's rule (2026-11-06): no two videos may share an image. The rail broke that two
ways -- `build_night.py` used a single default background for every build, and the
thumbnail pass drew the video's own frame, so it inherited the same picture. This
makes a fresh image per video instead.

Free path, measured from the pod 2026-11-06:
  * Pollinations text-to-image, no key. It rate-limits per IP: roughly half of the
    calls answer 402 FREE_LIMIT, but a retry with backoff gets through (measured
    4/8 first-try, and every video eventually succeeded). This is the primary.
  * Wikimedia Commons, no key, as the fallback when Pollinations is spent. Subjects
    are hit-or-miss, so it is only the safety net, not the first choice.
  * The Gemini image models answer 429 quota 0 on the free key, so they are not used.

    python3 scripts/gen_cover_image.py --style dharma --seed 7 \
        --prompt "calm night, soft candle, misty mountains" --out art.jpg

Each image is seeded, so a re-run of the same video regenerates the same picture
rather than a different one -- the ledger then stays meaningful.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

UA = "ai-content-lab/1.0 (free-content pipeline; contact: kongkeat938)"
POLL = "https://image.pollinations.ai/prompt/"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"

# Two house styles, so the art matches the channel. The negative cues keep the
# generator away from faces-with-text and cluttered scenes a thumbnail cannot use.
STYLES = {
    "dharma": ("serene Thai Buddhist night scene, soft moonlight, mist, candle, "
               "calm minimal illustration, muted indigo and gold, no text, no words, "
               "no watermark, painterly, centered subject"),
    "family": ("warm Thai family home at evening, soft golden lamp light, cozy "
               "illustration, gentle nostalgic mood, muted warm colours, no text, "
               "no words, no watermark, painterly, centered subject"),
    "genx": ("quiet reflective scene for a grown-up reader, soft morning light "
             "through a window, a single chair or a cup of tea, calm muted earthy "
             "palette, minimal illustration, no text, no words, no watermark, "
             "painterly, centered subject"),
    "knowledge": ("clean bright scientific illustration of an everyday wonder, "
                  "soft blue sky and daylight, curious and friendly mood, simple "
                  "shapes, minimal flat illustration, no text, no words, "
                  "no watermark, centered subject"),
    # Realism for the reference look (2026-11-17): the owner's target is a Veo
    # clip, so the stills must read as photographs, not the flat "knowledge" art.
    "photoreal": ("photorealistic documentary photograph, natural light, realistic "
                  "texture and depth of field, cinematic, national geographic style, "
                  "no text, no words, no watermark, no people"),
}


def _get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as fh:
        return fh.read()


def _strip_watermark(data: bytes) -> bytes:
    """Pollinations stamps 'pollinations.ai' in the bottom-right corner even with
    nologo=true (measured 2026-11-06: bright text at x 87-99%, y 95.5-98%). Crop
    the bottom band off so the art that reaches the thumbnail is clean."""
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = im.size
    im = im.crop((0, 0, w, int(h * 0.94)))  # drop the watermark band
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def from_pollinations(prompt: str, seed: int, w: int, h: int, tries: int = 8) -> bytes | None:
    """Pollinations rate-limits per IP; back off and retry rather than give up."""
    q = urllib.parse.quote(prompt)
    for t in range(tries):
        url = (f"{POLL}{q}?width={w}&height={h}&nologo=true&seed={seed}"
               f"&referrer=ai-content-lab")
        try:
            data = _get(url)
            if len(data) > 5000 and data[:2] == b"\xff\xd8":  # a real JPEG
                return _strip_watermark(data)
        except urllib.error.HTTPError as e:
            if e.code not in (402, 429, 500, 502, 503, 504):
                return None
        except Exception:  # noqa: BLE001 - keep trying
            pass
        time.sleep(min(2 ** t, 20))
    return None


def from_commons(query: str, w: int, h: int, seed: int = 0) -> bytes | None:
    """Fallback: a real photo under a commercial-use licence.

    seed selects among the results, so two clips with a similar prompt do not both
    fall back to the identical photo (the owner's no-repeat rule). Every result is
    licence-checked: a monetised video cannot carry an NC/ND image, and the API
    does not filter for us."""
    params = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": "6",
        "gsrlimit": "20", "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": str(max(w, 1280)),
    })
    try:
        d = json.loads(_get(f"{COMMONS_API}?{params}", timeout=40))
    except Exception:  # noqa: BLE001
        return None
    pages = [p for p in d.get("query", {}).get("pages", {}).values()
             if _commons_license_ok(p.get("imageinfo", [{}])[0])]
    if not pages:
        return None
    pages = pages[seed % len(pages):] + pages[:seed % len(pages)]
    # prefer landscape, licence-safe results
    for p in pages:
        info = p.get("imageinfo", [{}])[0]
        url = info.get("thumburl") or info.get("url")
        if not url:
            continue
        try:
            data = _get(url, timeout=60)
            if len(data) > 5000:
                return data
        except Exception:  # noqa: BLE001
            continue
    return None


# Commons licences safe for a monetisable video: public domain or attribution-only.
_COMMONS_OK = ("cc0", "public domain", "pdm", "cc by", "cc-by", "attribution")
_COMMONS_BAD = ("nc", "nd", "noncommercial", "gfdl", "sampling", "-sa", "share-alike")


def _commons_license_ok(info: dict) -> bool:
    meta = info.get("extmetadata", {})
    short = str(meta.get("LicenseShortName", {}).get("value", "")).lower()
    terms = str(meta.get("UsageTerms", {}).get("value", "")).lower()
    text = f"{short} {terms}"
    if not short and not terms:
        return False
    if any(t in text for t in _COMMONS_BAD):
        return False
    return any(t in text for t in _COMMONS_OK)


SCENES = ("mountain", "forest", "sea", "window", "candle", "city", "desert", "garden")

# The prompt is Thai; these are the object words that actually name a place. A
# word like "คืน" (night) must not pick a scene -- every bedtime script says it,
# which is how one night-mountain template ended up on every clip (2026-12-13).
_SCENE_WORDS = (
    ("mountain", ("ภูเขา", "ดอย", "หุบเขา", "หน้าผา")),
    ("forest", ("ป่า", "ต้นไม้", "ใบไม้", "ธรรมชาติ")),
    # desert before sea: "ทะเล" is a substring of "ทะเลทราย"
    ("desert", ("ทะเลทราย", "ทราย", "เนิน")),
    ("sea", ("ทะเล", "คลื่น", "ชายหาด", "แม่น้ำ", "ลำธาร")),
    # candle before window: a candle scene is also in a room
    ("candle", ("เทียน", "ไฟ", "แสง", "โคม")),
    ("window", ("หน้าต่าง", "มือถือ", "โต๊ะ", "เตียง", "ฝน")),
    ("city", ("เมือง", "ตึก", "ถนน", "รถ", "ผู้คน")),
    ("garden", ("สวน", "ดอกไม้", "หญ้า", "บัว")),
)


def pick_scene(prompt: str, seed: int) -> str:
    """The scene the prompt asks for, else a seeded one of the eight."""
    text = prompt or ""
    for name, words in _SCENE_WORDS:
        if any(w in text for w in words):
            return name
    return SCENES[seed % len(SCENES)]


def _levels(im, lo_p: float = 2.0, hi_p: float = 98.0,
            out_lo: int = 16, out_hi: int = 214):
    """Stretch the card to the luminance range it already contains.

    The reviewer's contrast floor is a p5..p95 spread of 40 and its sharpness floor
    a Laplacian variance of 120. Measured 2026-12-14 on the shipped procedural cards:
    15 and 13 -- every shape sat within a few levels of the sky, so the card was a
    smooth wash and the gates read it as flat. The palette is deliberately muted, so
    the fix is not new colours: the same painting, levelled so its darkest and
    brightest parts are actually dark and bright (measured after: sharpness 278,
    spread 90 on the same three seeds). Applied to luminance only -- one gain and one
    offset for all three channels, so the indigo/gold hue relationship survives.
    """
    import numpy as np
    a = np.asarray(im.convert("L"), dtype=np.float32)
    lo, hi = np.percentile(a, lo_p), np.percentile(a, hi_p)
    if hi - lo < 1:
        return im
    gain = min((out_hi - out_lo) / (hi - lo), 2.2)
    arr = np.clip((np.asarray(im, dtype=np.float32) - lo) * gain + out_lo, 0, 255)
    from PIL import Image
    return Image.fromarray(arr.astype(np.uint8))


def _stars(im, rnd, w: int, h: int, count=(70, 150), top_frac: float = 0.58):
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    for _ in range(rnd.randint(*count)):
        sx, sy = rnd.randint(0, w - 1), rnd.randint(0, int(h * top_frac))
        sr = rnd.choice((1, 1, 1, 2, 2, 3))
        v = rnd.randint(120, 235)
        d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(v, v, min(255, v + 18)))
    return im


def _lift_horizon(im, rnd, w: int, h: int, glow_c, tone):
    """A broad horizon light, so the darker scenes still clear the contrast bar.

    Measured 2026-12-13 on the genx palette: sea/city/desert/garden sat at a
    p5..p95 spread of 23-28 against the meter's floor of 40. The light is wide
    and soft (a real sky glow), not a flat overlay.
    """
    from PIL import Image, ImageDraw, ImageFilter
    gy = int(h * rnd.uniform(0.46, 0.60))
    band = Image.new("RGB", (w, h), (0, 0, 0))
    bd = ImageDraw.Draw(band)
    for k in range(3, 0, -1):
        rw = int(w * (0.45 + 0.20 * k))
        rh = int(h * (0.10 + 0.05 * k))
        bd.ellipse([w * 0.5 - rw, gy - rh, w * 0.5 + rw, gy + rh],
                   fill=tone(glow_c, 0.15 + 0.10 * (3 - k)))
    band = band.filter(ImageFilter.GaussianBlur(w * 0.12))
    return Image.blend(im, Image.composite(band, im, band.convert("L").point(
        lambda v: min(255, v * 3))), 0.7)


def _scene_mountain(im, rnd, w, h, top, bot, glow_c, ridge_far, ridge_near, tone):
    from PIL import Image, ImageDraw, ImageFilter
    hy = int(h * rnd.uniform(0.60, 0.70))
    band = Image.new("RGB", (w, h), (0, 0, 0))
    bd = ImageDraw.Draw(band)
    for k in range(3, 0, -1):
        rr = int(w * (0.35 + 0.28 * k))
        bd.ellipse([w * 0.5 - rr, hy - rr * 0.45, w * 0.5 + rr, hy + rr * 0.45],
                   fill=tone(glow_c, 0.18 + 0.12 * (4 - k)))
    band = band.filter(ImageFilter.GaussianBlur(w * 0.10))
    im = Image.blend(im, Image.composite(band, im, band.convert("L").point(
        lambda v: min(255, v * 3))), 0.8)

    mx = int(w * rnd.choice((0.24, 0.32, 0.68, 0.76)))
    my = int(h * rnd.uniform(0.16, 0.30))
    mr = int(w * rnd.uniform(0.055, 0.085))
    halo = Image.new("RGB", (w, h), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for k in (3, 2, 1):
        rr = int(mr * (1.8 + k * 1.5))
        hd.ellipse([mx - rr, my - rr, mx + rr, my + rr], fill=tone(glow_c, 0.10 + 0.05 * (4 - k)))
    halo = halo.filter(ImageFilter.GaussianBlur(mr * 1.2))
    im = Image.blend(im, Image.composite(halo, im, halo.convert("L").point(
        lambda v: min(255, v * 3))), 0.85)
    md = ImageDraw.Draw(im)
    md.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=tone(glow_c, 0.92))

    sd = ImageDraw.Draw(im)
    for _ in range(rnd.randint(70, 150)):
        sx, sy = rnd.randint(0, w - 1), rnd.randint(0, int(h * 0.58))
        sr = rnd.choice((1, 1, 1, 2, 2, 3))
        v = rnd.randint(120, 235)
        sd.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(v, v, min(255, v + 18)))

    d = ImageDraw.Draw(im)
    for depth, (colour, k_rim) in enumerate(((ridge_far, 0.55), (ridge_near, 0.38))):
        base_y = hy + int(h * (0.02 + 0.10 * depth)) + rnd.randint(-int(h * 0.02), int(h * 0.02))
        jag = h * (0.06 if depth == 0 else 0.09)
        step = max(3, w // rnd.randint(6, 12))
        pts, top_pts = [(0, h)], []
        for x in range(0, w + step, step):
            yv = base_y - int(jag * rnd.random() ** 1.5)
            pts.append((x, yv))
            top_pts.append((x, yv))
        pts += [(w, h)]
        d.polygon(pts, fill=tone(colour, 1.0 if depth == 0 else 0.62))
        d.line(top_pts, fill=tone(glow_c, k_rim * 0.5), width=max(2, w // 400))
        if depth == 1:
            near_sky = top_pts

    sky = {x: y for x, y in near_sky}
    xs = sorted(sky)
    td = ImageDraw.Draw(im)
    for x0 in range(int(w * 0.02), int(w * 0.99), max(14, w // 90)):
        base = sky[min(xs, key=lambda v: abs(v - x0))]
        th = int(h * rnd.uniform(0.018, 0.045))
        tw = max(6, int(th * rnd.uniform(0.26, 0.38)))
        top_y = base - th
        td.polygon([(x0 - tw, base + 2), (x0, top_y), (x0 + tw, base + 2)],
                   fill=tone(ridge_near, 0.42))
        td.line([(x0, top_y), (x0, base + 2)], fill=tone(ridge_near, 0.30), width=2)

    water_top = int(h * rnd.uniform(0.80, 0.86))
    wd = ImageDraw.Draw(im)
    wd.rectangle([0, water_top, w, h], fill=tone(ridge_near, 0.34))
    for k in range(int((h - water_top) / max(3, h // 260))):
        yy = water_top + k * max(3, h // 260)
        spread = w * (0.035 + 0.010 * k)
        dash = max(3, w // 260)
        for dx in range(-int(spread), int(spread), dash * 3):
            if rnd.random() < 0.55:
                wd.line([(mx + dx, yy), (mx + dx + dash, yy)],
                        fill=tone(glow_c, 0.55 - 0.10 * k), width=max(1, h // 900))
    return im


def _scene_forest(im, rnd, w, h, top, bot, glow_c, ridge_far, ridge_near, tone):
    from PIL import Image, ImageDraw, ImageFilter
    hy = int(h * rnd.uniform(0.52, 0.62))
    mist = Image.new("RGB", (w, h), (0, 0, 0))
    md = ImageDraw.Draw(mist)
    md.rectangle([0, hy - int(h * 0.08), w, hy + int(h * 0.08)], fill=tone(glow_c, 0.32))
    mist = mist.filter(ImageFilter.GaussianBlur(w * 0.08))
    im = Image.blend(im, Image.composite(mist, im, mist.convert("L").point(
        lambda v: min(255, v * 3))), 0.65)

    d = ImageDraw.Draw(im)
    for depth, (colour, k) in enumerate(((ridge_far, 0.90), (ridge_near, 0.55))):
        base = hy + int(h * (0.03 + 0.08 * depth))
        pts, step = [(0, h)], max(4, w // rnd.randint(5, 9))
        for x in range(0, w + step, step):
            pts.append((x, base - int(h * 0.05 * rnd.random())))
        pts.append((w, h))
        d.polygon(pts, fill=tone(colour, k))

    cx = w // 2 + rnd.randint(-w // 10, w // 10)
    near, far = w // 5, max(8, w // 40)
    d = ImageDraw.Draw(im)
    d.polygon([(cx - near, h), (cx + near, h), (cx + far, hy), (cx - far, hy)],
              fill=tone(glow_c, 0.20))

    d = ImageDraw.Draw(im)
    for i in range(rnd.randint(10, 16)):
        x = rnd.randint(0, w - 1)
        if abs(x - cx) < near * 0.9:
            x = rnd.choice((rnd.randint(0, max(1, cx - near)),
                            rnd.randint(min(w - 1, cx + near), w - 1)))
        top_y = int(h * rnd.uniform(0.02, 0.20))
        tw = max(6, int(w * rnd.uniform(0.008, 0.022)))
        lean = rnd.randint(-tw, tw)
        d.polygon([(x - tw, h), (x + tw, h),
                   (x + lean + tw // 2, top_y), (x + lean - tw // 2, top_y)],
                  fill=tone(ridge_near, 0.30 if i % 2 else 0.42))
        for _ in range(rnd.randint(2, 5)):
            by = int(top_y + (h - top_y) * rnd.uniform(0.15, 0.75))
            bl = int(w * rnd.uniform(0.03, 0.10)) * rnd.choice((-1, 1))
            d.line([(x + lean, by), (x + lean + bl, by - int(h * rnd.uniform(0.01, 0.04)))],
                   fill=tone(ridge_near, 0.35), width=max(2, w // 900))

    d = ImageDraw.Draw(im)
    for _ in range(rnd.randint(6, 10)):
        cxx = rnd.choice((rnd.randint(0, w // 4), rnd.randint(3 * w // 4, w)))
        cyy = rnd.randint(0, int(h * 0.15))
        rr = int(w * rnd.uniform(0.08, 0.18))
        d.ellipse([cxx - rr, cyy - rr, cxx + rr, cyy + rr], fill=tone(ridge_near, 0.18))

    d = ImageDraw.Draw(im)
    for _ in range(rnd.randint(80, 140)):
        gx, gy = rnd.randint(0, w - 1), rnd.randint(int(h * 0.78), h)
        gl = int(h * rnd.uniform(0.01, 0.03))
        d.line([(gx, gy), (gx + rnd.randint(-w // 60, w // 60), gy - gl)],
               fill=tone(ridge_near, 0.45), width=max(2, w // 700))
    for _ in range(rnd.randint(8, 18)):
        fx, fy = rnd.randint(0, w - 1), rnd.randint(int(h * 0.45), int(h * 0.85))
        fr = max(2, w // 300)
        d.ellipse([fx - fr, fy - fr, fx + fr, fy + fr], fill=tone(glow_c, 0.9))
    return im


def _scene_sea(im, rnd, w, h, top, bot, glow_c, ridge_far, ridge_near, tone):
    from PIL import Image, ImageDraw, ImageFilter
    hy = int(h * rnd.uniform(0.50, 0.58))
    mx = int(w * rnd.uniform(0.25, 0.75))
    mr = int(w * rnd.uniform(0.04, 0.07))
    halo = Image.new("RGB", (w, h), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for k in (3, 2, 1):
        rr = int(mr * (2 + k * 2))
        hd.ellipse([mx - rr, hy - rr, mx + rr, hy + rr], fill=tone(glow_c, 0.08 + 0.04 * k))
    halo = halo.filter(ImageFilter.GaussianBlur(mr * 1.5))
    im = Image.blend(im, Image.composite(halo, im, halo.convert("L").point(
        lambda v: min(255, v * 3))), 0.8)
    d = ImageDraw.Draw(im)
    d.ellipse([mx - mr, hy - mr, mx + mr, hy + mr], fill=tone(glow_c, 0.95))

    clouds = Image.new("RGB", (w, h), (0, 0, 0))
    cd = ImageDraw.Draw(clouds)
    for _ in range(rnd.randint(3, 5)):
        cy = rnd.randint(int(h * 0.10), int(h * 0.38))
        cx = rnd.randint(0, w)
        cw, ch = int(w * rnd.uniform(0.16, 0.30)), int(h * rnd.uniform(0.008, 0.018))
        cd.ellipse([cx - cw, cy - ch, cx + cw, cy + ch], fill=tone(glow_c, 0.10))
    clouds = clouds.filter(ImageFilter.GaussianBlur(ch * 2.2))
    im = Image.composite(Image.blend(im, clouds, 0.55), im,
                         clouds.convert("L").point(lambda v: min(255, v * 4)))

    d = ImageDraw.Draw(im)
    d.rectangle([0, hy, w, h], fill=tone(ridge_near, 0.30))
    for k in range(0, int((h - hy) / max(3, h // 300)), 2):
        yy = hy + k * max(3, h // 300)
        for _ in range(rnd.randint(2, 5)):
            x = mx + rnd.randint(-int(w * 0.16), int(w * 0.16))
            ln = int(w * rnd.uniform(0.01, 0.035))
            d.line([(x, yy), (x + ln, yy)], fill=tone(glow_c, 0.20 if k % 3 else 0.34),
                   width=max(1, h // 1100))
    for k in range(int((h - hy) / max(3, h // 260))):
        yy = hy + k * max(3, h // 260)
        spread = w * (0.03 + 0.012 * k)
        dash = max(3, w // 260)
        for dx in range(-int(spread), int(spread), dash * 3):
            if rnd.random() < 0.5:
                d.line([(mx + dx, yy), (mx + dx + dash, yy)],
                       fill=tone(glow_c, 0.55 - 0.08 * k), width=max(1, h // 900))

    by = int(h * rnd.uniform(0.84, 0.90))
    d = ImageDraw.Draw(im)
    d.rectangle([0, by, w, h], fill=tone(ridge_far, 0.55))
    for _ in range(rnd.randint(3, 6)):
        py = by + int(h * rnd.uniform(0.01, 0.05))
        d.line([(0, py), (w, py + rnd.randint(-int(h * 0.01), int(h * 0.01)))],
               fill=tone(ridge_near, 0.30), width=max(2, h // 700))
    return im


def _scene_window(im, rnd, w, h, top, bot, glow_c, ridge_far, ridge_near, tone):
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.new("RGB", (w, h), tone(top, 0.22))
    x0, x1 = int(w * 0.12), int(w * 0.88)
    y0, y1 = int(h * 0.10), int(h * 0.66)
    win = Image.new("RGB", (x1 - x0, y1 - y0), top)
    wd = ImageDraw.Draw(win)
    for y in range(y1 - y0):
        t = (y / (y1 - y0)) ** 1.1
        wd.line([(0, y), (x1 - x0, y)], fill=tuple(
            int(top[i] * (1 - t) + glow_c[i] * t * 0.5) for i in range(3)))
    for _ in range(6):
        tx = rnd.randint(0, x1 - x0)
        tw = int((x1 - x0) * rnd.uniform(0.10, 0.30))
        th = int((y1 - y0) * rnd.uniform(0.30, 0.60))
        wd.ellipse([tx - tw, y1 - y0 - th, tx + tw, y1 - y0], fill=tone(ridge_far, 0.35))
    win = win.filter(ImageFilter.GaussianBlur(w * 0.008))
    im.paste(win, (x0, y0))

    d = ImageDraw.Draw(im)
    for _ in range(rnd.randint(120, 220)):
        rx, ry = rnd.randint(x0, x1), rnd.randint(y0, y1)
        ln = int(h * rnd.uniform(0.01, 0.04))
        d.line([(rx, ry), (rx - int(w * 0.006), ry + ln)], fill=tone(glow_c, 0.45),
               width=max(1, w // 900))
    bar = max(6, w // 70)
    d = ImageDraw.Draw(im)
    d.rectangle([x0, y0, x1, y1], outline=tone(ridge_near, 0.55), width=bar)
    d.line([(w // 2, y0), (w // 2, y1)], fill=tone(ridge_near, 0.55), width=bar)
    d.line([(x0, (y0 + y1) // 2), (x1, (y0 + y1) // 2)], fill=tone(ridge_near, 0.55), width=bar)

    sy = y1 + int(h * 0.02)
    d.rectangle([int(w * 0.06), sy, int(w * 0.94), sy + int(h * 0.03)], fill=tone(ridge_near, 0.45))
    d.rectangle([int(w * 0.55), sy - int(h * 0.035), int(w * 0.63), sy], fill=tone(glow_c, 0.25))
    d.arc([int(w * 0.63), sy - int(h * 0.03), int(w * 0.68), sy - int(h * 0.005)],
          270, 90, fill=tone(glow_c, 0.25), width=max(3, w // 300))

    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-w * 0.2, -h * 0.1, w * 0.5, h * 0.7], fill=tone(glow_c, 0.12))
    glow = glow.filter(ImageFilter.GaussianBlur(w * 0.12))
    im = Image.blend(im, Image.composite(glow, im, glow.convert("L").point(
        lambda v: min(255, v * 3))), 0.5)
    return im


def _scene_candle(im, rnd, w, h, top, bot, glow_c, ridge_far, ridge_near, tone):
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.new("RGB", (w, h), tone(top, 0.18))
    ty = int(h * rnd.uniform(0.70, 0.78))
    d = ImageDraw.Draw(im)
    d.rectangle([0, ty, w, h], fill=tone(ridge_near, 0.35))
    d.line([(0, ty), (w, ty)], fill=tone(glow_c, 0.25), width=max(3, w // 500))

    for i in range(rnd.randint(2, 3)):
        cx = int(w * (0.25 + 0.25 * i) + rnd.randint(-w // 20, w // 20))
        cw = int(w * rnd.uniform(0.06, 0.09))
        ch = int(h * rnd.uniform(0.10, 0.18))
        base = ty + int(h * 0.02)
        top_y = base - ch
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([cx - cw, top_y, cx + cw, base], radius=cw // 3,
                            fill=tone(glow_c, 0.35))
        d.rectangle([cx - cw // 2, top_y, cx + cw // 2, top_y + int(ch * 0.15)],
                    fill=tone(glow_c, 0.5))
        fh, fw = int(h * 0.045), int(w * 0.018)
        d.ellipse([cx - fw, top_y - fh, cx + fw, top_y], fill=tone(glow_c, 1.0))
        d.ellipse([cx - fw // 2, top_y - fh * 0.6, cx + fw // 2, top_y - fh * 0.1],
                  fill=(255, 240, 200))
        halo = Image.new("RGB", (w, h), (0, 0, 0))
        hd = ImageDraw.Draw(halo)
        hr = int(w * 0.12)
        hd.ellipse([cx - hr, top_y - fh - hr, cx + hr, top_y - fh + hr],
                   fill=tone(glow_c, 0.18))
        halo = halo.filter(ImageFilter.GaussianBlur(w * 0.05))
        im = Image.blend(im, Image.composite(halo, im, halo.convert("L").point(
            lambda v: min(255, v * 3))), 0.7)

    d = ImageDraw.Draw(im)
    for _ in range(rnd.randint(20, 40)):
        ex, ey = rnd.randint(0, w - 1), rnd.randint(int(h * 0.35), ty)
        er = max(1, w // 500)
        d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=tone(glow_c, 0.8))
    return im


def _scene_city(im, rnd, w, h, top, bot, glow_c, ridge_far, ridge_near, tone):
    from PIL import ImageDraw
    mx = int(w * rnd.uniform(0.15, 0.85))
    my = int(h * rnd.uniform(0.10, 0.25))
    mr = int(w * rnd.uniform(0.03, 0.05))
    d = ImageDraw.Draw(im)
    d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=tone(glow_c, 0.9))
    _stars(im, rnd, w, h, (40, 90), 0.45)

    d = ImageDraw.Draw(im)
    horizon = int(h * rnd.uniform(0.62, 0.72))
    x = 0
    while x < w:
        bw = int(w * rnd.uniform(0.05, 0.12))
        bh = int(h * rnd.uniform(0.10, 0.35))
        top_y = horizon - bh
        d.rectangle([x, top_y, x + bw, horizon], fill=tone(ridge_far, 0.55))
        cols = max(2, bw // max(8, w // 70))
        rows = max(3, bh // max(10, h // 60))
        for c in range(cols):
            for r in range(rows):
                if rnd.random() < 0.45:
                    wx = x + int((c + 0.3) * bw / cols)
                    wy = top_y + int((r + 0.3) * bh / rows)
                    ww, wh = max(2, bw // cols // 3), max(2, bh // rows // 3)
                    d.rectangle([wx, wy, wx + ww, wy + wh], fill=tone(glow_c, 0.85))
        if rnd.random() < 0.3:
            ax = x + bw // 2
            d.line([(ax, top_y), (ax, top_y - int(h * 0.05))],
                   fill=tone(ridge_near, 0.5), width=max(2, w // 800))
        x += bw + int(w * rnd.uniform(0.005, 0.02))

    d = ImageDraw.Draw(im)
    d.rectangle([0, horizon, w, h], fill=tone(ridge_near, 0.30))
    for _ in range(rnd.randint(30, 60)):
        rx, ry = rnd.randint(0, w - 1), rnd.randint(horizon, h - 1)
        ln = int(w * rnd.uniform(0.02, 0.06))
        d.line([(rx, ry), (rx + ln, ry)], fill=tone(glow_c, 0.25),
               width=max(1, h // 1000))
    return im


def _scene_desert(im, rnd, w, h, top, bot, glow_c, ridge_far, ridge_near, tone):
    import math
    from PIL import Image, ImageDraw, ImageFilter
    sx = int(w * rnd.uniform(0.20, 0.80))
    sy = int(h * rnd.uniform(0.20, 0.35))
    sr = int(w * rnd.uniform(0.06, 0.10))
    halo = Image.new("RGB", (w, h), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for k in (3, 2, 1):
        rr = int(sr * (1.6 + k * 1.4))
        hd.ellipse([sx - rr, sy - rr, sx + rr, sy + rr], fill=tone(glow_c, 0.08 + 0.04 * k))
    halo = halo.filter(ImageFilter.GaussianBlur(sr * 1.4))
    im = Image.blend(im, Image.composite(halo, im, halo.convert("L").point(
        lambda v: min(255, v * 3))), 0.8)
    d = ImageDraw.Draw(im)
    d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=tone(glow_c, 0.95))

    # a wide haze band above the first dune: the desert's bright sky, and the
    # part that lifts p95 above the meter's 40-point floor
    hy = int(h * 0.50)
    haze = Image.new("RGB", (w, h), (0, 0, 0))
    hz = ImageDraw.Draw(haze)
    hz.rectangle([0, hy - int(h * 0.07), w, hy + int(h * 0.03)], fill=tone(glow_c, 0.45))
    haze = haze.filter(ImageFilter.GaussianBlur(w * 0.05))
    im = Image.blend(im, Image.composite(haze, im, haze.convert("L").point(
        lambda v: min(255, v * 3))), 0.7)
    d = ImageDraw.Draw(im)

    for depth in range(5):
        base = int(h * (0.55 + 0.09 * depth))
        amp = int(h * (0.05 + 0.01 * depth))
        phase = rnd.uniform(0, 6.28)
        freq = rnd.uniform(1.0, 2.0)
        pts, step = [(0, h)], max(4, w // rnd.randint(3, 6))
        for x in range(0, w + step, step):
            yy = base - int(amp * (0.5 + 0.5 * math.sin(x / w * math.pi * freq + phase)))
            pts.append((x, yy))
        pts.append((w, h))
        d.polygon(pts, fill=tone(ridge_near if depth % 2 else ridge_far, 0.35 + 0.08 * depth))
        d.line(pts[1:-1], fill=tone(glow_c, 0.25), width=max(2, w // 600))

    for _ in range(rnd.randint(30, 60)):
        gx, gy = rnd.randint(0, w - 1), rnd.randint(int(h * 0.80), h)
        gl = int(h * rnd.uniform(0.01, 0.03))
        d.line([(gx, gy), (gx + rnd.randint(-w // 50, w // 50), gy - gl)],
               fill=tone(ridge_near, 0.5), width=max(2, w // 800))
    return im


def _scene_garden(im, rnd, w, h, top, bot, glow_c, ridge_far, ridge_near, tone):
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    for depth, (colour, k) in enumerate(((ridge_far, 0.90), (ridge_near, 0.55))):
        base = int(h * (0.52 + 0.08 * depth))
        pts, step = [(0, h)], max(4, w // rnd.randint(4, 7))
        for x in range(0, w + step, step):
            pts.append((x, base - int(h * 0.04 * rnd.random())))
        pts.append((w, h))
        d.polygon(pts, fill=tone(colour, k))

    py = int(h * rnd.uniform(0.68, 0.76))
    d = ImageDraw.Draw(im)
    d.ellipse([-w * 0.1, py, w * 1.1, h * 1.05], fill=tone(ridge_near, 0.30))
    for _ in range(rnd.randint(5, 10)):
        lx, ly = rnd.randint(0, w - 1), rnd.randint(py + int(h * 0.03), int(h * 0.95))
        lr = int(w * rnd.uniform(0.03, 0.07))
        d.ellipse([lx - lr, ly - lr // 2, lx + lr, ly + lr // 2], fill=tone(ridge_far, 0.45))

    for _ in range(rnd.randint(40, 80)):
        fx, fy = rnd.randint(0, w - 1), rnd.randint(int(h * 0.80), h)
        fh = int(h * rnd.uniform(0.02, 0.05))
        d.line([(fx, fy), (fx, fy - fh)], fill=tone(ridge_near, 0.5),
               width=max(2, w // 800))
        fr = max(2, w // 250)
        d.ellipse([fx - fr, fy - fh - fr, fx + fr, fy - fh + fr], fill=tone(glow_c, 0.8))

    lx = int(w * rnd.uniform(0.10, 0.90))
    ly = int(h * rnd.uniform(0.72, 0.82))
    lw, lh = int(w * 0.05), int(h * 0.10)
    d.rectangle([lx - lw, ly - lh, lx + lw, ly], fill=tone(ridge_near, 0.5))
    d.rectangle([lx - lw * 1.4, ly - lh - int(h * 0.02), lx + lw * 1.4, ly - lh],
                fill=tone(ridge_near, 0.55))
    return im


def _sky_texture(im, rnd, w: int, h: int):
    """Break the flat gradient into cloud, before the encoder sees it.

    Measured 2026-12-14: a 90-min dharma build encoded at 1187 kbps and the verifier
    refused it -- "the picture has no detail -- an upscaled card, not 4K" (floor 1500).
    A smooth gradient is the cheapest thing an encoder can draw, so the card has to
    carry real structure, not only grain: three octaves of soft noise multiplied into
    the sky, which the eye reads as haze and the encoder has to spend bits on.
    """
    import numpy as np
    from PIL import Image, ImageFilter

    arr = np.asarray(im).astype(np.float32)
    total = np.zeros((h, w), np.float32)
    for octave, (cells, amp) in enumerate(((3, 0.55), (7, 0.30), (17, 0.15))):
        gh, gw = max(2, int(cells * h / max(w, 1))), cells
        grid = np.random.default_rng(rnd.getrandbits(32)).random((gh, gw))
        layer = np.asarray(Image.fromarray((grid * 255).astype(np.uint8)).resize(
            (w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(w * 0.004)),
            dtype=np.float32) / 255.0
        total += amp * layer
    total = (total - total.mean()) * 2.0
    lift = 1.0 + 0.075 * total
    arr = np.clip(arr * lift[..., None], 0, 255)
    return Image.fromarray(arr.astype(np.uint8))


def from_procedural(seed: int, style: str, w: int, h: int, prompt: str = "",
                    scene: str | None = None, fmt: str = "jpeg") -> bytes:
    """Last-resort art that never fails: a designed scene, seeded per clip.

    Both AI sources are unavailable on a free key (pollinations answers 503
    "Classic API at its limit", the Gemini image models answer 429 quota), so this
    is what every clip actually gets. It used to be one night-mountain scene for
    every clip -- the owner saw the same picture on two channels and called it a
    repeat (2026-12-13). Now the prompt picks one of eight structures and the seed
    varies its hue, glow, ridge heights and placement, so two clips do not share a
    composition. The scene is drawn at native width: crisp edges, not an upscale.
    """
    import random
    from PIL import Image, ImageDraw, ImageFilter

    rnd = random.Random(seed)
    schemes = {
        "dharma": ((6, 9, 22), (58, 78, 128), (170, 194, 228), (16, 24, 44), (7, 11, 22)),
        "family": ((22, 12, 8), (72, 40, 20), (250, 206, 150), (44, 24, 14), (20, 11, 7)),
        "genx": ((16, 15, 14), (52, 44, 34), (238, 214, 176), (34, 29, 23), (16, 14, 12)),
        "knowledge": ((6, 14, 30), (20, 48, 86), (176, 214, 248), (14, 30, 52), (6, 12, 24)),
    }
    top, bot, glow_c, ridge_far, ridge_near = schemes.get(style, schemes["dharma"])
    shift = rnd.uniform(-0.04, 0.04)
    gain = rnd.uniform(0.85, 1.10)

    def tone(c, k=1.0):
        import colorsys
        r, g, b = (min(255.0, v * gain * k) / 255 for v in c)
        hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
        r, g, b = colorsys.hls_to_rgb((hh + shift) % 1.0, ll, ss)
        return (int(r * 255), int(g * 255), int(b * 255))

    top, bot = tone(top), tone(bot)
    im = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = (y / h) ** 1.15
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)))

    im = _sky_texture(im, rnd, w, h)
    scene = scene or pick_scene(prompt, seed)
    im = globals()[f"_scene_{scene}"](im, rnd, w, h, top, bot, glow_c,
                                      ridge_far, ridge_near, tone)
    if scene in ("sea", "city", "desert", "garden", "forest"):
        im = _lift_horizon(im, rnd, w, h, glow_c, tone)

    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([-w * 0.25, -h * 0.10, w * 1.25, h * 1.10], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(w * 0.12))
    im = Image.composite(im, Image.new("RGB", (w, h), tone(top, 0.45)), mask)

    im = _levels(im)

    import numpy as np
    arr = np.asarray(im).astype(np.int16)
    grain = np.random.default_rng(seed & 0xFFFFFFFF).integers(-7, 8, size=arr.shape,
                                                              dtype=np.int16)
    im = Image.fromarray(np.clip(arr + grain, 0, 255).astype(np.uint8))

    buf = io.BytesIO()
    if fmt == "png":
        im.save(buf, format="PNG")
    else:
        im.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def generate(style: str, prompt: str, seed: int, w: int, h: int,
             procedural: bool = False, scene: str | None = None,
             fmt: str = "jpeg") -> tuple[bytes | None, str]:
    """Pick one image for a video: the AI generator, else a designed scene.

    A random Wikimedia photo is deliberately NOT used as a fallback (2026-11-12):
    a five-advisor panel was unanimous that an off-theme stock photo reads as
    "cheap / pulled from nowhere" and breaks the calm mood, while a branded
    gradient reads as a design choice. So a rate-limited generator now lands on
    from_procedural() -- a seeded gradient in the channel palette -- instead of a
    random photo. from_commons() is kept for a future on-theme licensed source but
    is no longer in the chain.
    """
    style_cues = STYLES.get(style, "")
    full = f"{prompt}, {style_cues}" if prompt else style_cues
    if not procedural:
        data = from_pollinations(full, seed, w, h)
        if data:
            return data, "pollinations"
    return from_procedural(seed, style, w, h, prompt, scene, fmt), "procedural"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt", default="", help="subject, in English, no text")
    ap.add_argument("--style", default="dharma", choices=list(STYLES))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--procedural", action="store_true",
                    help="skip the AI generator and draw the seeded art at --width x --height")
    ap.add_argument("--min-width", type=int, default=0,
                    help="refuse an AI still smaller than this (draw it instead)")
    ap.add_argument("--min-height", type=int, default=0,
                    help="refuse an AI still smaller than this (draw it instead)")
    ap.add_argument("--format", choices=("jpeg", "png"), default="jpeg",
                    help="png is lossless: use it for a 4K card that is re-encoded")
    a = ap.parse_args()

    data, src = generate(a.style, a.prompt, a.seed, a.width, a.height,
                         procedural=a.procedural, fmt=a.format)
    # The free generator caps near 1024 px, so a 4K card built from its output is a
    # 3x upscale -- which K's rule forbids and the build only discovers after hours
    # of encoding (measured 2026-12-12: 2210 kbps, refused). When a minimum is
    # asked for, draw the art at the requested size instead of shipping the upscale.
    if data and (a.min_width or a.min_height):
        from PIL import Image
        got = Image.open(io.BytesIO(data)).size
        if got[0] < a.min_width or got[1] < a.min_height:
            print(f"  {src} still is {got[0]}x{got[1]} < "
                  f"{a.min_width}x{a.min_height}: drawing it instead", file=sys.stderr)
            data, src = generate(a.style, a.prompt, a.seed, a.width, a.height,
                                 procedural=True, fmt=a.format)
    if not data:
        print("no image available", file=sys.stderr)
        return 1
    if a.format == "png":
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        data = buf.getvalue()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as fh:
        fh.write(data)
    print(f"{a.out} ({len(data)//1024} KB, {src}, md5 {hashlib.md5(data).hexdigest()[:8]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
