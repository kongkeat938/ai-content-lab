"""Dry-run the publish: build the cover, check the gates, mock the watch page.

Nothing is uploaded. This produces what a real post would carry, so it can be
reviewed before anything goes live.

    python3 scripts/publish_sim.py --video out/demo_short_v3.mp4 --photo /tmp/ref5/img00_00.jpg
"""
from __future__ import annotations

import argparse
import json
import random
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import thumb_gate  # noqa: E402

F_BOLD = os.path.join(ROOT, "assets", "fonts", "Kanit-Bold.ttf")
F_REG = os.path.join(ROOT, "assets", "fonts", "Prompt-Regular.ttf")

TITLE = "คืนนี้ไม่ต้องแก้ปัญหาอะไร"
KICKER = "คืนนี้"
HEADLINE = "ไม่ต้องแก้ปัญหาอะไร"
CHANNEL = "Kongkeat · ธรรมะก่อนนอน"


LAYOUTS = [
    ("bottom_left", dict(ax=0.06, ay=0.54, align="left", size=0.20, kicker="above")),
    ("center_high", dict(ax=0.50, ay=0.34, align="center", size=0.17, kicker="above")),
    ("top_left", dict(ax=0.06, ay=0.09, align="left", size=0.15, kicker="below")),
    ("bottom_right", dict(ax=0.94, ay=0.58, align="right", size=0.18, kicker="above")),
    ("center_low", dict(ax=0.50, ay=0.62, align="center", size=0.15, kicker="below")),
]
LAYOUT_LEDGER = os.path.join(ROOT, "content", "cover_layout_ledger.json")

STYLES = [
    dict(name="cream_gold", font="Kanit-Bold.ttf", head=(252, 248, 238, 255),
         kick=(238, 196, 92, 255), effect="stroke"),
    dict(name="ice_teal", font="Kanit-SemiBold.ttf", head=(236, 246, 250, 255),
         kick=(120, 220, 205, 255), effect="glow"),
    dict(name="pink_violet", font="Prompt-SemiBold.ttf", head=(255, 240, 246, 255),
         kick=(214, 160, 255, 255), effect="shadow"),
    dict(name="white_bar", font="NotoSansThai.ttf", head=(255, 255, 255, 255),
         kick=(255, 214, 120, 255), effect="box"),
    dict(name="mint_sun", font="Kanit-Bold.ttf", head=(240, 255, 245, 255),
         kick=(255, 200, 120, 255), effect="gradient"),
]


def pick_layout(avoid: int = 1) -> tuple:
    """Pick a layout and a type style at random, never repeating the last clip."""
    data = {"used": [], "styles": []}
    if os.path.exists(LAYOUT_LEDGER):
        with open(LAYOUT_LEDGER) as f:
            data.update(json.load(f))
    used, styles_used = data["used"][-40:], data.get("styles", [])[-40:]

    pool = [l for l in LAYOUTS if l[0] not in used[-avoid:]] or LAYOUTS
    lid, spec = random.choice(pool)
    style_pool = [s for s in STYLES if s["name"] not in styles_used[-avoid:]] or STYLES
    style = random.choice(style_pool)

    used.append(lid)
    styles_used.append(style["name"])
    os.makedirs(os.path.dirname(LAYOUT_LEDGER), exist_ok=True)
    with open(LAYOUT_LEDGER, "w") as f:
        json.dump({"used": used[-40:], "styles": styles_used[-40:]}, f, indent=2)
    return lid, dict(spec, style=style)


def cover(photo: str, w: int, h: int, out: str, layout: tuple) -> None:
    lid, spec = layout
    im = Image.open(photo).convert("RGB")
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((left, top, left + w, top + h))
    im = Image.eval(im, lambda v: int(v * 0.82))

    scrim = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(scrim)
    anchor_y = spec["ay"]
    for y in range(h):
        rel = abs(y / h - anchor_y)
        scrim_v = max(0.0, 0.55 - rel) / 0.55
        d.line([(0, y), (w, y)], fill=int(205 * scrim_v))
    im = Image.composite(Image.new("RGB", (w, h), (6, 8, 14)), im, scrim).convert("RGBA")

    d = ImageDraw.Draw(im, "RGBA")
    stroke = max(3, h // 240)

    def fit(text: str, start: int, limit: float, fpath: str) -> ImageFont.FreeTypeFont:
        size = start
        while size > 24:
            f = ImageFont.truetype(fpath, size)
            if d.textlength(text, font=f) + 2 * stroke <= limit:
                return f
            size -= 4
        return ImageFont.truetype(F_BOLD, 24)

    style = spec["style"]
    fpath = os.path.join(ROOT, "assets", "fonts", style["font"])
    if not os.path.exists(fpath):
        fpath = F_BOLD
    f_big = fit(HEADLINE, int(h * spec["size"]), w * 0.86, fpath)
    f_kick = ImageFont.truetype(fpath, max(22, int(f_big.size * 0.38)))

    def place(text: str, font, yy: int, fill) -> None:
        tw = d.textlength(text, font=font)
        if spec["align"] == "left":
            x = int(w * spec["ax"])
        elif spec["align"] == "right":
            x = int(w * spec["ax"]) - tw
        else:
            x = int(w * spec["ax"] - tw / 2)
        effect = style["effect"]

        if effect == "box":
            pad = int(font.size * 0.18)
            d.rounded_rectangle([x - pad, yy - pad, x + tw + pad, yy + font.size * 1.35 + pad],
                                radius=int(font.size * 0.18), fill=(10, 12, 18, 190))
            d.text((x, yy), text, font=font, fill=fill)
            return
        if effect == "shadow":
            sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(sh).text((x + int(font.size * 0.05), yy + int(font.size * 0.05)),
                                    text, font=font, fill=(0, 0, 0, 210))
            im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(font.size * 0.08)))
        if effect == "glow":
            gl = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(gl).text((x, yy), text, font=font, fill=fill[:3] + (150,))
            im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(font.size * 0.16)))
        if effect == "gradient":
            mask = Image.new("L", im.size, 0)
            ImageDraw.Draw(mask).text((x, yy), text, font=font, fill=255,
                                      stroke_width=stroke, stroke_fill=255)
            grad = Image.new("RGB", im.size, fill[:3])
            gd = ImageDraw.Draw(grad)
            for gy in range(h):
                k = gy / h
                gd.line([(0, gy), (w, gy)], fill=tuple(
                    int(c * (1.25 - 0.5 * k)) for c in fill[:3]))
            im.paste(grad, (0, 0), mask)
            d.text((x, yy), text, font=font, fill=None, stroke_width=stroke,
                   stroke_fill=(0, 0, 0, 120))
            return
        d.text((x, yy), text, font=font, fill=fill, stroke_width=stroke,
               stroke_fill=(0, 0, 0, 235))

    y = int(h * spec["ay"])
    if spec["kicker"] == "above":
        place(KICKER, f_kick, y, style["kick"])
        place(HEADLINE, f_big, y + int(f_kick.size * 1.35), style["head"])
    else:
        place(HEADLINE, f_big, y, style["head"])
        place(KICKER, f_kick, y + int(f_big.size * 1.22), style["kick"])
    im.convert("RGB").save(out)


def mock(video: str, out: str) -> None:
    """A phone-shaped watch page: cover, title, channel, first line, actions."""
    w, h = 1080, 1920
    bg = Image.new("RGB", (w, h), (15, 15, 15))
    d = ImageDraw.Draw(bg)
    tmp = out + ".frame.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "12", "-i", video,
                    "-frames:v", "1", "-vf", "scale=1080:-2", tmp], check=True,
                    stdin=subprocess.DEVNULL)
    shot = Image.open(tmp)
    shot = shot.crop((0, 0, 1080, min(shot.height, 1500)))
    bg.paste(shot, (0, 0))

    f1 = ImageFont.truetype(F_BOLD, 58)
    f2 = ImageFont.truetype(F_REG, 42)
    f3 = ImageFont.truetype(F_REG, 34)
    y = shot.height + 30
    d.text((40, y), TITLE, font=f1, fill=(240, 240, 240))
    d.text((40, y + 80), f"{CHANNEL}  ·  1 view  ·  just now", font=f3, fill=(170, 170, 170))
    d.text((40, y + 160), "ฟังแล้วฝากความคิดเห็นว่าใช่สำหรับคุณไหม 🙏", font=f2, fill=(200, 200, 200))
    d.text((40, y + 240), "#ธรรมะ #ก่อนนอน #ปล่อยวาง #shorts", font=f3, fill=(120, 170, 240))
    bg.save(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="out/demo_short_v3.mp4")
    ap.add_argument("--photo", required=True)
    ap.add_argument("--out", default="out/publish_sim")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    shutil.copy(a.video, os.path.join(a.out, "short.mp4"))

    layout = pick_layout()
    cover(a.photo, 1280, 720, os.path.join(a.out, "cover_1280x720.png"), layout)
    cover(a.photo, 1080, 1920, os.path.join(a.out, "cover_1080x1920.png"), layout)
    mock(a.video, os.path.join(a.out, "mock_watch_page.png"))

    ledger = thumb_gate.load()
    ok16, why16 = thumb_gate.check(os.path.join(a.out, "cover_1280x720.png"), "dharma", ledger)
    ok9, why9 = thumb_gate.check(os.path.join(a.out, "cover_1080x1920.png"), "dharma", ledger)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", a.video], capture_output=True, text=True,
                                stdin=subprocess.DEVNULL).stdout)

    meta = {
        "title": f"{TITLE} | ธรรมะก่อนนอน",
        "description": ("คืนนี้ถ้าคุณยังลืมตาอยู่ ไม่ต้องแก้ปัญหาอะไร...\n\n"
                        "ฟัง 40 วินาที แล้วปล่อยให้ความเงียบทำงาน\n\n"
                        "#ธรรมะ #ก่อนนอน #ปล่อยวาง #shorts"),
        "tags": ["ธรรมะ", "ก่อนนอน", "ปล่อยวาง", "นอนไม่หลับ", "dharma", "shorts"],
        "category": "Education",
        "language": "th",
        "privacy": "public",
        "madeForKids": False,
        "duration_s": round(dur, 2),
        "cover_layout": layout[0],
        "cover_style": layout[1]["style"]["name"],
        "thumbnail_16x9": "cover_1280x720.png",
        "thumbnail_9x16": "cover_1080x1920.png",
        "gates": {
            "duration_under_60": dur <= 60,
            "cover_16x9_unique": {"ok": ok16, "why": why16},
            "cover_9x16_unique": {"ok": ok9, "why": why9},
        },
    }
    with open(os.path.join(a.out, "metadata.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(json.dumps(meta["gates"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
