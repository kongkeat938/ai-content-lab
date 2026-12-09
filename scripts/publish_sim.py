"""Dry-run the publish: build the cover, check the gates, mock the watch page.

Nothing is uploaded. This produces what a real post would carry, so it can be
reviewed before anything goes live.

    python3 scripts/publish_sim.py --video out/demo_short_v3.mp4 --photo /tmp/ref5/img00_00.jpg
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import thumb_gate  # noqa: E402

F_BOLD = os.path.join(ROOT, "assets", "fonts", "Kanit-Bold.ttf")
F_REG = os.path.join(ROOT, "assets", "fonts", "Prompt-Regular.ttf")

TITLE = "คืนนี้ไม่ต้องแก้ปัญหาอะไร"
KICKER = "คืนนี้"
HEADLINE = "ไม่ต้องแก้ปัญหาอะไร"
CHANNEL = "Kongkeat · ธรรมะก่อนนอน"


def cover(photo: str, w: int, h: int, out: str) -> None:
    im = Image.open(photo).convert("RGB")
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((left, top, left + w, top + h))
    im = Image.eval(im, lambda v: int(v * 0.82))

    scrim = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(scrim)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=int(200 * max(0.0, (y / h - 0.35)) / 0.65))
    im = Image.composite(Image.new("RGB", (w, h), (6, 8, 14)), im, scrim)

    d = ImageDraw.Draw(im, "RGBA")

    def fit(text: str, start: int, limit: float) -> ImageFont.FreeTypeFont:
        size = start
        while size > 24:
            f = ImageFont.truetype(F_BOLD, size)
            if d.textlength(text, font=f) <= limit:
                return f
            size -= 4
        return ImageFont.truetype(F_BOLD, 24)

    f_kick = ImageFont.truetype(F_BOLD, int(h * 0.075))
    f_big = fit(HEADLINE, int(h * 0.20), w * 0.88)
    f_small = ImageFont.truetype(F_REG, int(h * 0.038))

    x = int(w * 0.06)
    y = int(h * 0.52)
    d.text((x, y), KICKER, font=f_kick, fill=(238, 196, 92, 255),
           stroke_width=max(2, h // 400), stroke_fill=(0, 0, 0, 220))
    d.text((x, y + int(h * 0.09)), HEADLINE, font=f_big, fill=(252, 248, 238, 255),
           stroke_width=max(3, h // 240), stroke_fill=(0, 0, 0, 235))
    d.text((int(w * 0.06), int(h * 0.06)), CHANNEL, font=f_small, fill=(205, 212, 226, 210))
    im.save(out)


def mock(video: str, out: str) -> None:
    """A phone-shaped watch page: cover, title, channel, first line, actions."""
    w, h = 1080, 1920
    bg = Image.new("RGB", (w, h), (15, 15, 15))
    d = ImageDraw.Draw(bg)
    tmp = out + ".frame.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "12", "-i", video,
                    "-frames:v", "1", "-vf", "scale=1080:-2", tmp], check=True)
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

    cover(a.photo, 1280, 720, os.path.join(a.out, "cover_1280x720.png"))
    cover(a.photo, 1080, 1920, os.path.join(a.out, "cover_1080x1920.png"))
    mock(a.video, os.path.join(a.out, "mock_watch_page.png"))

    ledger = thumb_gate.load()
    ok16, why16 = thumb_gate.check(os.path.join(a.out, "cover_1280x720.png"), "dharma", ledger)
    ok9, why9 = thumb_gate.check(os.path.join(a.out, "cover_1080x1920.png"), "dharma", ledger)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", a.video], capture_output=True, text=True).stdout)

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
