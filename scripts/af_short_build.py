#!/usr/bin/env python3
"""Build one vertical 4K Short from a list of Thai lines, then say what it is.

The pictures are drawn here, the voice is gTTS, the bed is two sine partials, so nothing in the
file carries someone else's rights. Each slide is held for exactly as long as its own narration,
which is why the text and the voice cannot drift apart.

    python3 scripts/af_short_build.py --lines lines.txt --out out/short.mp4 \
        --title "ทำไมท้องฟ้าสีส้มตอนพระอาทิตย์ตก"

Then judge it before it goes anywhere:

    python3 tools/af_media.py audit out/short.mp4 --listen
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile

W, H, FPS = 2160, 3840, 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_BOLD = os.path.join(ROOT, "assets", "fonts", "Kanit-Bold.ttf")
FONT_REG = os.path.join(ROOT, "assets", "fonts", "Kanit-Regular.ttf")

# dusk, warm to deep: the picture follows the story instead of repeating one card
# dark sky, warm band at the horizon: the white text and the sun both need contrast to exist
PALETTE = [
    ((12, 12, 32), (196, 74, 44)),
    ((14, 13, 36), (206, 84, 46)),
    ((16, 14, 40), (214, 94, 50)),
    ((18, 15, 44), (220, 104, 56)),
    ((20, 16, 48), (222, 112, 64)),
    ((18, 16, 50), (206, 104, 78)),
    ((16, 17, 52), (176, 96, 100)),
    ((14, 16, 50), (128, 84, 122)),
    ((12, 14, 46), (84, 70, 120)),
]


def _static_ffmpeg() -> None:
    """Put static_ffmpeg's binaries on PATH, from a sys.path that cannot shadow it.

    scripts/progress.py sits next to this file and is imported as `progress`, so
    static_ffmpeg's own `from progress.bar import Bar` died with "ModuleNotFoundError:
    'progress' is not a package" whenever this ran from the scripts directory (2026-12-24).
    af_short_cut.py already imported it cleanly for exactly this reason; the guard now lives
    here too instead of one-repo-two-behaviours.
    """
    saved = list(sys.path)
    here = os.path.dirname(os.path.abspath(__file__))
    # A relative entry ("scripts") shadows it just as well as the absolute one, so compare
    # resolved paths -- the build worked while a test that inserted "scripts" still died.
    sys.path[:] = [x for x in sys.path
                   if x not in ("", here) and os.path.abspath(x) != here]
    try:
        import static_ffmpeg

        static_ffmpeg.add_paths()
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"2: no ffmpeg (install ffmpeg or static-ffmpeg): {exc}")
    finally:
        sys.path[:] = saved


def ffmpeg() -> str:
    if shutil.which("ffmpeg"):
        return shutil.which("ffmpeg")
    _static_ffmpeg()
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit("2: static_ffmpeg ran but put no ffmpeg on PATH")
    return exe


def ffprobe() -> str:
    if shutil.which("ffprobe"):
        return shutil.which("ffprobe")
    _static_ffmpeg()
    exe = shutil.which("ffprobe")
    if not exe:
        raise SystemExit("2: static_ffmpeg ran but put no ffprobe on PATH")
    return exe


def duration(path: str) -> float:
    r = subprocess.run([ffprobe(), "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise SystemExit(f"2: cannot read duration of {path}")


def say(text: str, path: str) -> float:
    from gtts import gTTS

    gTTS(text, lang="th", slow=False).save(path)
    return duration(path)


def wrap(draw, text: str, font, maxw: int) -> list[str]:
    """Thai has no spaces, so break on width, not on words."""
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) <= maxw or not cur:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def slide(path: str, text: str, idx: int, total: int) -> None:
    from PIL import Image, ImageDraw, ImageFont

    top, bottom = PALETTE[min(idx, len(PALETTE) - 1)]
    col = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / H
        col.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    im = col.resize((W, H), Image.BILINEAR)
    d = ImageDraw.Draw(im, "RGBA")

    # a low sun that sinks a little on every slide: the picture carries the argument.
    # The ground starts at a fixed horizon so the lower third is never empty black.
    horizon = int(H * 0.62)
    r = int(W * 0.30)
    sun_y = horizon - int(r * (0.55 - 0.04 * idx))
    d.ellipse((W // 2 - r - 12, sun_y - r - 12, W // 2 + r + 12, sun_y + r + 12),
              fill=(255, 248, 226, 120))       # a rim, so the disc keeps an edge against the sky
    d.ellipse((W // 2 - r, sun_y - r, W // 2 + r, sun_y + r), fill=(255, 214, 148, 255))
    d.rectangle((0, horizon, W, H), fill=(14, 16, 38, 255))
    for i in range(26):                      # the ground keeps depth instead of one flat block
        d.rectangle((0, horizon + i * 10, W, horizon + i * 10 + 10),
                    fill=(14 + i, 16 + i, 38 + 2 * i))

    f_big = ImageFont.truetype(FONT_BOLD, 132)
    f_small = ImageFont.truetype(FONT_REG, 78)
    y = 360
    for part in wrap(d, text, f_big, W - 260):
        d.text((130, y), part, font=f_big, fill=(255, 255, 255), stroke_width=6, stroke_fill=(20, 16, 30))
        y += 176
    # a quiet progress line, so a viewer knows how far in they are
    d.rounded_rectangle((130, H - 250, W - 130, H - 226), 12, fill=(255, 255, 255, 60))
    d.rounded_rectangle((130, H - 250, 130 + int((W - 260) * (idx + 1) / total), H - 226), 12,
                        fill=(255, 214, 150, 255))
    d.text((130, H - 196), "เกร็ดความรู้รอบตัว", font=f_small, fill=(255, 255, 255, 190))
    im.save(path, "PNG")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", required=True, help="one Thai line per slide")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--gap", type=float, default=0.30,
                    help="silence after each line, seconds (the gate reads >30%% of 1 s windows "
                         "under -50 dBFS as 'mostly silence')")
    ap.add_argument("--bed", type=float, default=0.07,
                    help="bed volume, 0 disables; below ~0.05 the gaps measure as silence")
    a = ap.parse_args(argv)

    lines = [l.strip() for l in open(a.lines, encoding="utf-8") if l.strip()]
    if not lines:
        raise SystemExit("2: no lines to say")

    tmp = tempfile.mkdtemp(prefix="af_short_")
    try:
        pieces, times = [], []
        for i, line in enumerate(lines):
            p = os.path.join(tmp, f"v{i:02d}.mp3")
            times.append(say(line, p))
            pieces.append(p)
            print(f"  line {i + 1}/{len(lines)}: {times[-1]:.1f}s  {line[:44]}")

        # one narration track, built by concatenating with a gap so the slides can follow it
        sil = os.path.join(tmp, "sil.mp3")
        subprocess.run([ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i",
                        f"anullsrc=r=24000:cl=mono", "-t", str(a.gap), "-c:a", "libmp3lame", sil],
                       check=True, stdin=subprocess.DEVNULL)
        listing = os.path.join(tmp, "list.txt")
        with open(listing, "w") as fh:
            for p in pieces:
                fh.write(f"file '{p}'\nfile '{sil}'\n")
        voice = os.path.join(tmp, "voice.mp3")
        subprocess.run([ffmpeg(), "-y", "-v", "error", "-f", "concat", "-safe", "0",
                        "-i", listing, "-c:a", "libmp3lame", voice],
                       check=True, stdin=subprocess.DEVNULL)

        slides = []
        for i, line in enumerate(lines):
            p = os.path.join(tmp, f"s{i:02d}.png")
            slide(p, line, i, len(lines))
            slides.append(p)

        # Each slide is held for its own line plus the gap, and it *moves*: a still frame is not
        # a video -- upload_gate refused this builder's first clip with "21s of frozen picture
        # in 5 event(s) -- a still frame is not a video" (2026-12-24). A slow zoom keeps the
        # card readable while the picture changes every frame.
        segs = []
        for i, (p, t) in enumerate(zip(slides, times)):
            hold = t + (a.gap if i < len(times) - 1 else 0.0)
            seg = os.path.join(tmp, f"v{i:02d}.mp4")
            frames = max(int(round(hold * FPS)), 2)
            zoom = f"zoompan=z='1+0.06*on/{frames}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'" \
                   f":s={W}x{H}:fps={FPS}"
            subprocess.run([ffmpeg(), "-y", "-v", "error", "-loop", "1", "-i", p,
                            "-vf", f"{zoom},format=yuv420p", "-frames:v", str(frames),
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                            "-r", str(FPS), seg],
                           check=True, stdin=subprocess.DEVNULL)
            segs.append(seg)

        total = sum(times) + a.gap * max(len(times) - 1, 0)
        concat = os.path.join(tmp, "slides.txt")
        with open(concat, "w") as fh:
            for seg in segs:
                fh.write(f"file '{seg}'\n")
        silent = os.path.join(tmp, "video.mp4")
        subprocess.run([ffmpeg(), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", concat,
                        "-c", "copy", silent],
                       check=True, stdin=subprocess.DEVNULL)

        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        if a.bed > 0:
            bed = os.path.join(tmp, "bed.wav")
            subprocess.run([ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i",
                            f"sine=frequency=110:duration={total:.2f}", "-f", "lavfi", "-i",
                            f"sine=frequency=165:duration={total:.2f}", "-filter_complex",
                            "[0:a]volume=0.6[a];[1:a]volume=0.4[b];[a][b]amix=inputs=2,"
                            f"afade=t=in:d=1.5,afade=t=out:st={max(total - 2, 0):.2f}:d=2[o]",
                            "-map", "[o]", "-ar", "48000", bed],
                           check=True, stdin=subprocess.DEVNULL)
            subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", silent, "-i", voice, "-i", bed,
                            "-filter_complex",
                            f"[2:a]volume={a.bed}[b];[1:a][b]amix=inputs=2:duration=first:dropout_transition=0,"
                            "loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=level_in=1:level_out=1:limit=0.79:attack=5:release=50:level=disabled[a]",
                            "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
                            "-b:a", "192k", "-ac", "2", "-shortest", a.out],
                           check=True, stdin=subprocess.DEVNULL)
        else:
            subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", silent, "-i", voice,
                            "-filter_complex", "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=level_in=1:level_out=1:limit=0.79:attack=5:release=50:level=disabled[a]",
                            "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
                            "-b:a", "192k", "-ac", "2", "-shortest", a.out],
                           check=True, stdin=subprocess.DEVNULL)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nbuilt {a.out}  {duration(a.out):.1f}s  {os.path.getsize(a.out) / 1e6:.1f} MB  {W}x{H}")
    if a.title:
        print(f"title: {a.title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
