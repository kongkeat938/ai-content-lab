"""A 45-second vertical short, built with the structure learned in docs/EFFECTS.md.

hook (0-3 s) -> three escalating beats -> payoff that loops back. 4K vertical,
calm palette, slow push on every card, voice plus a ducked bed.

    python3 scripts/make_demo_short.py --out out/demo_short_4k.mp4
"""
from __future__ import annotations

import argparse
import asyncio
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_BOLD = os.path.join(ROOT, "assets", "fonts", "Kanit-Bold.ttf")
FONT_REG = os.path.join(ROOT, "assets", "fonts", "Prompt-Regular.ttf")
W, H, FPS = 2160, 3840, 30

CARDS = [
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


def gradient() -> Image.Image:
    top, bottom = (9, 14, 30), (32, 46, 78)
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    return im


def card(title: str, sub: str, idx: int) -> Image.Image:
    im = gradient()
    d = ImageDraw.Draw(im, "RGBA")
    # moon on the right third, mist bands across the lower third
    mx, my, r = int(W * 0.66), int(H * 0.30), 150
    for k in range(6, 0, -1):
        d.ellipse([mx - r * k // 4, my - r * k // 4, mx + r * k // 4, my + r * k // 4],
                  fill=(236, 228, 200, 6))
    d.ellipse([mx - r, my - r, mx + r, my + r], fill=(240, 233, 208, 34))
    for i in range(7):
        y = int(H * 0.52) + i * 170
        d.ellipse([-int(W * 0.5) + i * 40, y, int(W * 1.2), y + 260],
                  fill=(120, 140, 180, 8 + i))
    f1 = ImageFont.truetype(FONT_BOLD, 128)
    f2 = ImageFont.truetype(FONT_REG, 76)

    def mid(text: str, font, y: int, fill) -> None:
        w = d.textlength(text, font=font)
        d.text(((W - w) / 2, y), text, font=font, fill=fill)

    mid(title, f1, int(H * 0.40), (245, 240, 228, 255))
    mid(sub, f2, int(H * 0.40) + 190, (198, 208, 226, 230))
    mid(f"{idx + 1}", f2, int(H * 0.86), (150, 165, 190, 120))
    return im


FF = shutil.which("ffmpeg") or (os.path.join(_STATIC, "bin", "linux", "ffmpeg") if _STATIC else "ffmpeg")
FP = shutil.which("ffprobe") or (os.path.join(_STATIC, "bin", "linux", "ffprobe") if _STATIC else "ffprobe")


def run(cmd: list) -> None:
    cmd = [FF if c == "ffmpeg" else FP if c == "ffprobe" else c for c in cmd]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        sys.exit(f"ffmpeg failed:\n{' '.join(cmd[:8])}...\n{p.stderr[-1500:]}")


def narrate(texts: list, out: str) -> None:
    import edge_tts

    async def one(text: str, path: str) -> None:
        await edge_tts.Communicate(text, "th-TH-NiwatNeural", rate="-10%").save(path)

    parts = []
    tmp = tempfile.mkdtemp()
    for i, t in enumerate(texts):
        p = os.path.join(tmp, f"v{i}.mp3")
        asyncio.run(one(t, p))
        parts.append(p)
    listing = os.path.join(tmp, "list.txt")
    with open(listing, "w") as f:
        for p in parts:
            f.write(f"file '{p}'\n")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listing,
         "-af", "apad=pad_dur=1.2", "-ar", "48000", "-ac", "2", out])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/demo_short_4k.mp4")
    ap.add_argument("--seconds-per-card", type=float, default=9.0)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    tmp = tempfile.mkdtemp()

    segs = []
    for i, (t, s) in enumerate(CARDS):
        img = os.path.join(tmp, f"card{i}.png")
        card(t, s, i).save(img)
        seg = os.path.join(tmp, f"seg{i}.mp4")
        frames = int(FPS * a.seconds_per_card)
        run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", img,
             "-vf", (f"zoompan=z='min(zoom+{0.12 / frames:.6f},1.12)'"
                     f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                     f":d={frames}:s={W}x{H}:fps={FPS},"
                     "noise=c0s=5:c0f=t+u:c1s=0:c2s=0,vignette=angle=0.5"),
             "-t", f"{a.seconds_per_card}", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "18", "-pix_fmt", "yuv420p", seg])
        segs.append(seg)

    listing = os.path.join(tmp, "segs.txt")
    with open(listing, "w") as f:
        for s in segs:
            f.write(f"file '{s}'\n")
    silent = os.path.join(tmp, "silent.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listing,
         "-c", "copy", silent])

    voice = os.path.join(tmp, "voice.wav")
    try:
        narrate(VOICE, voice)
    except Exception as exc:  # the free TTS service rate-limits; the bed still works
        print(f"voice unavailable ({type(exc).__name__}); rendering with the bed only")
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             f"anullsrc=r=48000:cl=stereo", "-t", f"{dur:.2f}", "-c:a", "pcm_s16le", voice])
    dur = float(subprocess.run([FP, "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", silent], capture_output=True, text=True).stdout)
    mix = (f"[0:a]volume=1.6[vo];"
           f"anoisesrc=color=brown:amplitude=0.05:duration={dur:.2f},lowpass=f=420,"
           f"volume=0.35[bed];"
           f"[vo][bed]amix=inputs=2:duration=longest:dropout_transition=0,apad,"
           f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
           f"aformat=channel_layouts=stereo[out]")
    run(["ffmpeg", "-y", "-v", "error", "-i", voice, "-filter_complex", mix,
         "-map", "[out]", "-t", f"{dur:.2f}", "-c:a", "pcm_s16le", "-ar", "48000",
         "-ac", "2", os.path.join(tmp, "mix.wav")])

    run(["ffmpeg", "-y", "-v", "error", "-i", silent, "-i", os.path.join(tmp, "mix.wav"),
         "-map", "0:v", "-map", "1:a", "-t", f"{dur:.2f}", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
         "-movflags", "+faststart", a.out])
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
