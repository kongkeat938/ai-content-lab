"""Build a vertical short from real photographs, text as an overlay.

The first demo drew gradient cards, which looked like a slide, not a video.
This version starts from photographs (fetched by scripts/fetch_images.py), adds
a slow push, a warm grade and a lower-third caption over a scrim, and mixes a
voice with a calm bed from assets/music.

    python3 scripts/make_demo_short.py --images /tmp/ref4k --size 1080x1920
"""
from __future__ import annotations

import argparse
import asyncio
import glob
import os
import shutil
import subprocess
import sys
import tempfile

try:
    import static_ffmpeg

    static_ffmpeg.add_paths()
    _STATIC = os.path.dirname(static_ffmpeg.__file__)
except Exception:
    _STATIC = ""

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FONT_BOLD = os.path.join(ROOT, "assets", "fonts", "Kanit-Bold.ttf")
FONT_REG = os.path.join(ROOT, "assets", "fonts", "Kanit-Regular.ttf")
FF = shutil.which("ffmpeg") or (os.path.join(_STATIC, "bin", "linux", "ffmpeg") if _STATIC else "ffmpeg")
FP = shutil.which("ffprobe") or (os.path.join(_STATIC, "bin", "linux", "ffprobe") if _STATIC else "ffprobe")

LINES = [
    ("คุณไม่ได้อ่อนแอ", "แค่เหนื่อยมานาน"),
    ("คืนนี้ไม่ต้องแก้ปัญหาอะไร", "ไม่ต้องตัดสินตัวเอง"),
    ("วางมือลง แล้วหายใจเข้าลึก ๆ", "หนึ่งครั้งก็พอ"),
    ("ความเงียบไม่ได้ว่างเปล่า", "มันกำลังพักให้คุณ"),
    ("หลับเถอะ", "พรุ่งนี้ค่อยว่ากัน"),
]
VOICE = [
    "คุณไม่ได้อ่อนแอ แค่เหนื่อยมานาน",
    "คืนนี้ไม่ต้องแก้ปัญหาอะไร ไม่ต้องตัดสินตัวเอง",
    "วางมือลง แล้วหายใจเข้าลึก ๆ หนึ่งครั้งก็พอ",
    "ความเงียบไม่ได้ว่างเปล่า มันกำลังพักให้คุณ",
    "หลับเถอะ พรุ่งนี้ค่อยว่ากัน",
]


def run(cmd: list) -> None:
    cmd = [FF if c == "ffmpeg" else FP if c == "ffprobe" else c for c in cmd]
    p = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        sys.exit(f"ffmpeg failed:\n{' '.join(cmd[:10])}\n{p.stderr[-1200:]}")


def frame(photo: str, title: str, sub: str, w: int, h: int, out: str) -> None:
    """Cover-crop the photo to the frame, then draw the caption over a scrim."""
    im = Image.open(photo).convert("RGB")
    scale = max(w / im.width, h / im.height)
    im = im.resize((max(w, int(im.width * scale)), max(h, int(im.height * scale))), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((left, top, left + w, top + h))

    scrim = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(scrim)
    start = int(h * 0.52)
    for y in range(start, h):
        sd.line([(0, y), (w, y)], fill=int(215 * (y - start) / (h - start)))
    im = Image.composite(Image.new("RGB", (w, h), (4, 6, 12)), im, scrim)

    d = ImageDraw.Draw(im, "RGBA")
    f1 = ImageFont.truetype(FONT_BOLD, max(34, w // 20))
    f2 = ImageFont.truetype(FONT_REG, max(24, w // 32))
    y = int(h * 0.70)

    def mid(text: str, font, yy: int, fill) -> None:
        d.text(((w - d.textlength(text, font=font)) / 2, yy), text, font=font, fill=fill)

    mid(title, f1, y, (247, 242, 232, 255))
    mid(sub, f2, y + int(w // 16), (206, 214, 230, 235))
    im.save(out)


def depth_mask(w: int, h: int, out: str) -> None:
    """White centre, black edges: keeps the middle sharp and softens the rim."""
    import math

    m = Image.new("L", (w, h), 0)
    px = m.load()
    cx, cy = w / 2, h / 2
    r = min(w, h) * 0.62
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            d = math.hypot((x - cx) / 1.0, (y - cy) * 1.15)
            v = max(0.0, min(1.0, 1.25 - (d / r) ** 2))
            v = int(255 * v)
            px[x, y] = v
            if x + 1 < w:
                px[x + 1, y] = v
            if y + 1 < h:
                px[x, y + 1] = v
                if x + 1 < w:
                    px[x + 1, y + 1] = v
    m.save(out)


def narrate(texts: list, out: str) -> None:
    import edge_tts

    async def one(text: str, path: str) -> None:
        await edge_tts.Communicate(text, "th-TH-NiwatNeural", rate="-10%").save(path)

    tmp = tempfile.mkdtemp()
    parts = []
    for i, t in enumerate(texts):
        p = os.path.join(tmp, f"v{i}.mp3")
        asyncio.run(one(t, p))
        parts.append(p)
    listing = os.path.join(tmp, "list.txt")
    with open(listing, "w") as f:
        for p in parts:
            f.write(f"file '{p}'\n")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listing,
         "-ar", "48000", "-ac", "2", out])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", required=True, help="directory of photographs")
    ap.add_argument("--out", default="out/demo_short.mp4")
    ap.add_argument("--size", default="2160x3840")
    ap.add_argument("--seconds", type=float, default=8.0)
    ap.add_argument("--ss", type=float, default=0.0, help="supersample factor (0 = auto)")
    ap.add_argument("--bed", default="assets/music/bed-calm-ambient-space-texture.mp3")
    a = ap.parse_args()
    w, h = (int(x) for x in a.size.split("x"))
    ss = a.ss or (2.0 if w <= 1080 else 1.3)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    photos = sorted(p for p in glob.glob(os.path.join(a.images, "*.jpg")))
    if len(photos) < len(LINES):
        photos = (photos * len(LINES))[: len(LINES)]
    tmp = tempfile.mkdtemp()
    fps = 30
    mask = os.path.join(tmp, "mask.png")
    depth_mask(int(w * ss), int(h * ss), mask)

    segs = []
    for i, (title, sub) in enumerate(LINES):
        still = os.path.join(tmp, f"f{i}.png")
        frame(photos[i % len(photos)], title, sub, w, h, still)
        seg = os.path.join(tmp, f"s{i}.mp4")
        # 60 fps at 2x, then downscaled: sub-pixel steps survive the rounding
        # that makes a slow zoompan look shaky.
        frames = int(60 * a.seconds)
        step = 0.14 / frames
        run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", still, "-loop", "1", "-i", mask,
             "-filter_complex",
             (f"[0:v]scale={int(w * ss)}:{int(h * ss)}:flags=lanczos+accurate_rnd,"
              f"zoompan=z='min(zoom+{step:.8f},1.14)'"
              f":x='iw/2-(iw/zoom/2)+sin(on/{frames / 3:.1f})*iw*0.006'"
              f":y='ih/2-(ih/zoom/2)-on*ih*0.00018'"
              f":d={frames}:s={int(w * ss)}x{int(h * ss)}:fps=60[big];"
              "[big]split=2[sharp][soft0];[soft0]gblur=sigma=26:steps=2[soft];"
              "[sharp][soft][1:v]maskedmerge,"
              f"scale={w}:{h}:flags=lanczos,"
              "unsharp=5:5:0.7:5:5:0.0,noise=c0s=3:c0f=t+u:c1s=0:c2s=0,vignette=angle=0.42,"
              "eq=saturation=0.96:gamma=1.01,format=yuv420p[v]"),
             "-map", "[v]", "-t", f"{a.seconds}", "-c:v", "libx264",
             "-preset", "veryfast", "-crf", "19", "-r", "30", seg])
        segs.append(seg)

    listing = os.path.join(tmp, "segs.txt")
    with open(listing, "w") as f:
        for s in segs:
            f.write(f"file '{s}'\n")
    silent = os.path.join(tmp, "silent.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", silent])
    dur = float(subprocess.run([FP, "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", silent], capture_output=True, text=True,
                                stdin=subprocess.DEVNULL).stdout)

    voice = os.path.join(tmp, "voice.wav")
    try:
        narrate(VOICE, voice)
    except Exception as exc:
        print(f"voice unavailable ({type(exc).__name__}); bed only")
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
             "-t", f"{dur:.2f}", "-c:a", "pcm_s16le", voice])

    mix = ("[0:a]volume=1.7,apad[vo];[1:a]volume=0.30,afade=t=in:st=0:d=2[bed];"
           "[vo][bed]amix=inputs=2:duration=longest:dropout_transition=0,"
           "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[out]")
    run(["ffmpeg", "-y", "-v", "error", "-i", voice, "-stream_loop", "-1", "-i", a.bed,
         "-filter_complex", mix, "-map", "[out]", "-t", f"{dur:.2f}",
         "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", os.path.join(tmp, "mix.wav")])

    run(["ffmpeg", "-y", "-v", "error", "-i", silent, "-i", os.path.join(tmp, "mix.wav"),
         "-map", "0:v", "-map", "1:a", "-t", f"{dur:.2f}", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
         "-movflags", "+faststart", a.out])
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
