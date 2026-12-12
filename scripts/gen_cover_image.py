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


def from_procedural(seed: int, style: str, w: int, h: int) -> bytes:
    """Last-resort art that never fails: a designed night scene, seeded per clip.

    Both AI sources are unavailable on a free key (pollinations answers 503
    "Classic API at its limit", the Gemini image models answer 429 quota), so this
    is what every clip actually gets. It used to be a gradient with soft blobs,
    which flattened into beige fog once backdrop() levelled it -- the owner looked
    at a 4K frame on 2026-12-05 and said so. Now it draws a scene with structure:
    a deep sky, a low glow, layered ridges, stars and a vignette. The seed turns
    the hue, the glow position and the ridge heights, so no two clips are alike.
    """
    import random
    from PIL import Image, ImageDraw, ImageFilter

    rnd = random.Random(seed)
    schemes = {
        "dharma": ((8, 12, 28), (22, 34, 62), (150, 176, 214), (16, 24, 44), (7, 11, 22)),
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

    # horizon glow: the sky lifts just above the ridge line, so the silhouette reads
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

    # the moon: a crisp disc with a halo, placed away from the centre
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

    # stars, upper half only, sized to survive the 2x upscale
    sd = ImageDraw.Draw(im)
    for _ in range(rnd.randint(70, 150)):
        sx, sy = rnd.randint(0, w - 1), rnd.randint(0, int(h * 0.58))
        sr = rnd.choice((1, 1, 1, 2, 2, 3))
        v = rnd.randint(120, 235)
        sd.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(v, v, min(255, v + 18)))

    # two ridges, each with a rim light so the edge is visible against the sky.
    # The draw handle must be rebuilt: every blend above returned a new image, and
    # a stale handle painted the ridges onto a discarded one (found 2026-12-05).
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

    # A pine treeline on the near ridge. Without it every frame is a smooth gradient and
    # a 4K file measures as "no patch carries detail" (measured 2026-11-30: sharpest
    # patch 75 against 300 for a picture with real detail). Trees are drawn crisp at
    # native width -- real edges, not an upscale.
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

    # still water: a dark band with the moon's reflection broken into crisp dashes, which
    # also gives the lower third real edges instead of another gradient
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

    # vignette: darken the corners, keep the centre open
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([-w * 0.25, -h * 0.10, w * 1.25, h * 1.10], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(w * 0.12))
    im = Image.composite(im, Image.new("RGB", (w, h), tone(top, 0.45)), mask)

    # fine grain so the flat areas are not plastic. Seeded from the clip seed, because
    # Image.effect_noise has its own RNG and two calls with the same seed stopped
    # producing identical bytes (caught by test_gen_cover_image in CI, 2026-12-05).
    import numpy as np
    arr = np.asarray(im).astype(np.int16)
    grain = np.random.default_rng(seed & 0xFFFFFFFF).integers(-7, 8, size=arr.shape,
                                                              dtype=np.int16)
    im = Image.fromarray(np.clip(arr + grain, 0, 255).astype(np.uint8))

    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def generate(style: str, prompt: str, seed: int, w: int, h: int,
             procedural: bool = False) -> tuple[bytes | None, str]:
    """Pick one image for a video: the AI generator, else the branded gradient.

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
    return from_procedural(seed, style, w, h), "procedural"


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
    a = ap.parse_args()

    data, src = generate(a.style, a.prompt, a.seed, a.width, a.height,
                         procedural=a.procedural)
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
                                 procedural=True)
    if not data:
        print("no image available", file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as fh:
        fh.write(data)
    print(f"{a.out} ({len(data)//1024} KB, {src}, md5 {hashlib.md5(data).hexdigest()[:8]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
