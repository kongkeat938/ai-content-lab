#!/usr/bin/env python3
"""Build a clip out of REAL footage: one licence-clean b-roll shot per line.

Why this exists (2026-12-05): the owner looked at the channels and said the
picture never changes -- every Short and every long-form was the same dim still
with the same cover, and "4K" was a 4K frame around a soft generated image. The
free image sources had died (pollinations 503, Gemini free image quota 0), so the
procedural fallback -- a gradient with blobs -- was what actually shipped.

Real footage is the one source that is free, keyless, licence-clean, detailed at
4K, and *moving*: fetch_broll.py (Coverr) serves 1080p mp4s, video_grade.py holds
the owner-approved look, and this file lays one shot per spoken line with a Thai
caption, crossfading between them. Every clip is recorded in a ledger, so no two
videos ever show the same shot (K's no-repeat rule).

    python3 scripts/make_reel.py --lines lines.txt --out work/reel/x.mp4 \
        --size 2160x3840 --queries "candle,rain window,misty forest" \
        --ledger content/broll_ledger.json --id short_204
    python3 scripts/make_reel.py --lines lines.txt --audio voice.mp3 \
        --out long.mp4 --size 3840x2160 --seconds-per-line 20
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import fetch_broll  # noqa: E402
import thai_text  # noqa: E402  -- the one Thai line breaker
import video_grade  # noqa: E402  -- the one approved b-roll grade

FONT_BOLD = os.path.join(ROOT, "assets", "fonts", "Prompt-Bold.ttf")
FONT_REG = os.path.join(ROOT, "assets", "fonts", "Prompt-Regular.ttf")
FPS = 30
MIN_LUMA = 95.0          # below this a shot reads muddy ('ขุ่นมัว'), K's complaint
XFADE = 0.6
# tv range + bt709 on every encode: a full-range (pc) tag plays washed-out or
# crushed, and short_standard refuses anything that does not declare tv/bt709.
COLOR = ["-color_range", "tv", "-colorspace", "bt709",
         "-color_primaries", "bt709", "-color_trc", "bt709"]
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
       "-pix_fmt", "yuv420p", "-r", str(FPS), *COLOR]

# Themed searches per channel. A shot is picked per line, so a 40 s Short shows
# 6-10 different places instead of one cover.
THEMES = {
    "dharma": ["candle", "fire", "rain window", "misty forest", "lake",
               "water ripples", "night sky", "moon", "lotus", "temple",
               "leaves", "clouds", "sunset"],
    "genx": ["rain window", "clouds", "sunset", "ocean", "misty forest",
             "window", "night city", "mountain", "leaves"],
    "kongkeat": ["night city", "window", "rain", "clouds", "mountain"],
}


def sh(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True,
                   stdin=subprocess.DEVNULL)


def dur(path: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True,
                       stdin=subprocess.DEVNULL)
    return float(r.stdout.strip())


wrap = thai_text.wrap


def caption_layout(text: str, w: int, h: int, vertical: bool) -> dict:
    """The font, lines and plate geometry for one caption.

    Shared by caption_png() and test_reel.py, so the test measures the geometry
    that is actually drawn instead of a copy of it.
    """
    probe = Image.new("RGBA", (1, 1))
    d = ImageDraw.Draw(probe)
    size = int(w * (0.062 if vertical else 0.038))
    floor = int(w * (0.040 if vertical else 0.026))
    max_w = int(w * (0.84 if vertical else 0.62))
    f = ImageFont.truetype(FONT_BOLD, size)
    inset = int(size * 0.2)
    lines = thai_text.wrap(d, text, f, max_w - inset)
    # The whole line goes on screen: shrink the type until it fits in three lines
    # rather than dropping the tail (measured 2026-12-12: the tail was dropped).
    while len(lines) > 3 and size > floor:
        size -= max(1, size // 10)
        f = ImageFont.truetype(FONT_BOLD, size)
        inset = int(size * 0.2)
        lines = thai_text.wrap(d, text, f, max_w - inset)
    lh = int(size * 1.42)
    pad = int(size * 0.62)
    widest = max((d.textlength(l, font=f) for l in lines), default=0)
    box_w = int(widest) + inset + pad * 2
    box_h = pad * 2 + lh * len(lines)
    return {"font": f, "size": size, "lines": lines, "lh": lh, "pad": pad,
            "inset": inset, "widest": widest, "box_w": box_w, "box_h": box_h,
            "left": max(0, (w - box_w) // 2),
            "top": int(h * 0.80) if vertical else int(h - box_h - h * 0.10)}


def caption_png(text: str, path: str, w: int, h: int, vertical: bool) -> None:
    """Thai caption over a soft dark plate: word-wrapped, never cut off.

    Measured 2026-12-12: this renderer still broke between characters while
    make_short had learned better, so a shipped Short read "อธิบายค / วามรู้สึก"
    and the reviewer refused it (2/5).
    """
    lay = caption_layout(text, w, h, vertical)
    f, lines, lh, pad = lay["font"], lay["lines"], lay["lh"], lay["pad"]
    inset, box_w, box_h = lay["inset"], lay["box_w"], lay["box_h"]
    left, top, size = lay["left"], lay["top"], lay["size"]
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((left, top, left + box_w, top + box_h), int(size * 0.35),
                        fill=(8, 10, 22, 196))
    d.rectangle((left, top + int(size * 0.3), left + int(size * 0.16),
                 top + box_h - int(size * 0.3)), fill=(255, 196, 92, 255))
    y = top + pad
    for l in lines:
        d.text((left + pad + inset, y), l, font=f, fill=(255, 255, 255, 255))
        y += lh
    im.save(path, "PNG")


def vertical_chain(w: int, h: int, luma: float) -> str:
    """A 4:5 crop of the shot over a blurred fill of itself.

    A 9:16 crop of a 1080p landscape shot is a 607x1080 window blown up 3.5x --
    soft, the exact thing the owner called "no 4K". A 4:5 window keeps the shot
    almost full-bleed (70% of the frame) at 1.25x, so the detail is real, and the
    blurred fill plus the caption plate make the rest look composed, not empty.
    """
    g = video_grade.broll_gamma(luma)
    norm = "" if g == 1.0 else f"eq=gamma={g},"
    band = int(w * 5 / 4) // 2 * 2
    y = int(h * 0.09)
    return (f"[0:v]split=2[bg0][fg0];"
            f"[bg0]scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},boxblur=16:2,eq=brightness=-0.14:saturation=0.85[bg];"
            f"[fg0]scale={w}:{band}:flags=lanczos,unsharp=5:5:0.55:3:3:0.0,"
            f"cas=0.6[fg];"
            f"[bg][fg]overlay=(W-w)/2:{y},fps={FPS},{norm}{video_grade.GRADE},"
            f"setsar=1[base]")


def scene(clip: str, cap: str, seconds: float, w: int, h: int, out: str) -> None:
    vertical = h > w
    if vertical:
        chain = vertical_chain(w, h, fetch_broll.mean_luma(clip))
    else:
        chain = f"[0:v]{video_grade.broll_chain(fetch_broll.mean_luma(clip), w=w, h=h, fps=FPS)}[base]"
    vf = (f"{chain};[base][1:v]overlay=0:0,format=yuv420p[v]")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", clip,
        "-loop", "1", "-i", cap, "-filter_complex", vf, "-map", "[v]",
        *ENC, "-t", f"{seconds:.3f}", out])


def xfade(parts: list[str], out: str, xf: float = XFADE) -> None:
    if len(parts) == 1:
        shutil.copyfile(parts[0], out)
        return
    ds = [dur(p) for p in parts]
    inputs: list[str] = []
    for p in parts:
        inputs += ["-i", p]
    fc, off, prev = [], ds[0] - xf, "[0:v]"
    for i in range(1, len(parts)):
        lbl = f"[vx{i}]"
        fc.append(f"{prev}[{i}:v]xfade=transition=fade:duration={xf}:"
                  f"offset={off:.3f}{lbl}")
        prev = lbl
        off += ds[i] - xf
    sh(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex",
        ";".join(fc), "-map", prev, *ENC, "-movflags", "+faststart", out])


def upscale(src: str, dst: str, w: int, h: int) -> None:
    """One final pass to the 4K master: lanczos + light sharpen + grain + dither.

    Measured 2026-12-05: building the scene filters at 4K cost 37.5 s per 5 s of
    footage; at 1080p-class it is 10.7 s, and this single pass restores the same
    detail for a fraction of the work (grain also kills 8-bit banding).
    """
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", src,
        "-vf", (f"scale={w}:{h}:flags=lanczos,unsharp=5:5:0.35:3:3:0.0,"
                "noise=alls=3:allf=t,format=yuv420p"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        *COLOR, "-c:a", "copy", "-movflags", "+faststart", dst])


def mux_audio(video: str, audio: str, out: str) -> None:
    """-14 LUFS / -3 dBTP, the same target every other rail uses."""
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", audio,
        "-map", "0:v", "-map", "1:a", "-c:v", "copy",
        "-af", "loudnorm=I=-14:TP=-3:LRA=11", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", out])


def load_ledger(path: str | None) -> dict:
    if path and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except ValueError:
            pass
    return {"used": {}}


def save_ledger(path: str | None, led: dict) -> None:
    if not path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(led, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def pick_shot(queries: list[str], avoid: set[str], work: str,
              index: int, titles: set[str] | None = None
              ) -> tuple[str, dict] | None:
    """Download one unused, bright, moving shot. None if every query is spent.

    Walks every hit of a query, not just the first: a rejected first hit (already
    used, too dark, same title as an earlier line) must not cost the whole query.
    `avoid` holds Coverr video ids; `titles` stops one clip showing the same kind
    of shot twice (three different "sunlight through leaves" hits still read as
    one picture)."""
    # A hit whose title shares no word with the search is a different subject:
    # "rain window" returned a glass office facade, and the cover of a dharma
    # Short was a Scrabble tile close-up (measured 2026-12-05). A wrong subject
    # is worse than no footage, so an unmatched hit is never used -- the caller
    # falls back to stills when the pool runs dry.
    def _relevant(h: dict, q: str) -> bool:
        title = str(h.get("title", "")).lower()
        return any(w in title for w in q.lower().split() if len(w) >= 4)

    for qi in range(len(queries)):
        q = queries[(index + qi) % len(queries)]
        for h in fetch_broll.search(q, page_size=24):
            if str(h.get("id")) in avoid:
                continue
            if not fetch_broll.usable(h, min_height=1080, min_dur=5.0, max_dur=40.0):
                continue
            title = str(h.get("title", "")).strip().lower()
            if titles and title in titles:
                continue
            if not _relevant(h, q):
                continue
            dst = os.path.join(work, f"src_{index:02d}.mp4")
            if fetch_broll.download(h, dst, quality="1080p", min_luma=MIN_LUMA):
                return dst, h
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", required=True, help="one Thai caption per line")
    ap.add_argument("--out", required=True)
    ap.add_argument("--audio", help="voice track; lines are timed by their length")
    ap.add_argument("--seconds-per-line", type=float, default=5.0)
    ap.add_argument("--size", default="3840x2160", help="WxH (2160x3840 = Short)")
    ap.add_argument("--queries", help="comma-separated Coverr searches")
    ap.add_argument("--theme", default="dharma", choices=sorted(THEMES))
    ap.add_argument("--ledger", default=os.path.join(ROOT, "content", "broll_ledger.json"))
    ap.add_argument("--id", default="reel", help="who is using the shots (ledger)")
    ap.add_argument("--work", help="scratch dir (default: alongside --out)")
    args = ap.parse_args()

    w, h = (int(x) for x in args.size.lower().split("x"))
    rw, rh = (1920, 1080) if w >= h else (1080, 1920)
    with open(args.lines, encoding="utf-8") as fh:
        lines = [l.strip() for l in fh if l.strip()]
    if not lines:
        raise SystemExit("no lines")
    queries = ([q.strip() for q in args.queries.split(",") if q.strip()]
               if args.queries else THEMES[args.theme])

    total = dur(args.audio) if args.audio else args.seconds_per_line * len(lines)
    weights = [max(1, len(l)) for l in lines]
    per = [total * x / sum(weights) for x in weights]

    work = args.work or os.path.join(os.path.dirname(os.path.abspath(args.out)),
                                     "reel_work")
    os.makedirs(work, exist_ok=True)
    led = load_ledger(args.ledger)
    avoid = set(led["used"])
    credits, parts = [], []
    for i, (line, secs) in enumerate(zip(lines, per)):
        got = pick_shot(queries, avoid, work, i)
        if not got:
            raise SystemExit(f"no unused shot left for line {i + 1}")
        clip, hit = got
        name = str(hit.get("base_filename") or hit.get("id"))
        avoid.add(str(hit.get("id")))
        led["used"][name] = args.id
        cap = os.path.join(work, f"cap_{i:02d}.png")
        caption_png(line, cap, rw, rh, vertical=rh > rw)
        part = os.path.join(work, f"part_{i:02d}.mp4")
        scene(clip, cap, secs + XFADE, rw, rh, part)
        parts.append(part)
        credits.append({"line": i + 1, **fetch_broll.attribution(hit)})
        print(f"  {i + 1}/{len(lines)} {secs:5.1f}s  {hit.get('title', '')[:44]}",
              flush=True)

    joined = os.path.join(work, "joined.mp4")
    xfade(parts, joined)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    staged = joined
    if args.audio:
        staged = os.path.join(work, "joined_audio.mp4")
        mux_audio(joined, args.audio, staged)
    upscale(staged, args.out, w, h)
    save_ledger(args.ledger, led)
    with open(os.path.splitext(args.out)[0] + ".credits.json", "w",
              encoding="utf-8") as fh:
        json.dump({"footage": credits, "license": "Coverr (free commercial use)"},
                  fh, ensure_ascii=False, indent=1)
    print(f"{args.out}: {dur(args.out):.1f}s {w}x{h} {len(parts)} scenes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
