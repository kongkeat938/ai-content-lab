#!/usr/bin/env python3
"""Cut one section of a finished long-form build into a vertical Short.

The long-form file is the source of truth: the picture, the narration and the card
are already approved, so a Short is a crop of work that passed the gate, never a
second render of the same words. A 16:9 frame cropped to 9:16 would cut the mural
in half, so the clip is letterboxed over a blurred copy of itself.

    python3 scripts/af_short_cut.py --video work/pcsev/video.mp4 \
        --receipt work/pcsev/receipt.json --section 3 --out content/af_shorts/x.mp4
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

W, H = 2160, 3840   # af_upload refuses a Short that is not 4K vertical


def exe(name: str) -> str:
    saved = list(sys.path)
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [x for x in sys.path
                   if x not in ("", here) and os.path.abspath(x) != here]
    try:
        import static_ffmpeg
        static_ffmpeg.add_paths()
    except ImportError:
        pass
    finally:
        sys.path[:] = saved
    p = shutil.which(name)
    if not p:
        raise SystemExit(f"2: no {name}")
    return p


def section_window(receipt: dict, section: int, pad: float) -> tuple[float, float]:
    secs = [float(x) for x in receipt["video_info"]["chapter_seconds"]]
    if not 0 <= section < len(secs):
        raise SystemExit(f"2: section {section} out of range (0..{len(secs)-1})")
    start = sum(secs[:section])
    return max(0.0, start - pad), secs[section] + 2 * pad


def cut(video: str, out: str, start: float, length: float) -> None:
    # The blurred copy fills 2160x3840; the untouched frame sits in the middle at
    # full width, so no part of the mural is cropped away.
    vf = (
        "[0:v]split=2[bg][fg];"
        f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H},boxblur=40:2,eq=brightness=-0.08[b];"
        f"[fg]scale={W}:-2[f];"
        "[b][f]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]"
    )
    subprocess.run([
        exe("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", video,
        "-filter_complex", vf, "-map", "[v]", "-map", "0:a:0",
        "-c:v", "libx264", "-preset", "faster", "-crf", "20", "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", out,
    ], check=True, stdin=subprocess.DEVNULL)


def probe(path: str) -> dict:
    raw = subprocess.run([exe("ffprobe"), "-v", "error", "-print_format", "json",
                          "-show_format", "-show_streams", path],
                         capture_output=True, text=True, check=True,
                         stdin=subprocess.DEVNULL).stdout
    return json.loads(raw)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--receipt", help="receipt written by af_longform_build.py")
    ap.add_argument("--section", type=int, default=0)
    ap.add_argument("--start", type=float, help="seconds; overrides --section")
    ap.add_argument("--length", type=float, help="seconds; overrides --section")
    ap.add_argument("--pad", type=float, default=0.0)
    a = ap.parse_args(argv)

    if a.start is not None and a.length is not None:
        start, length = a.start, a.length
    else:
        if not a.receipt:
            raise SystemExit("2: --receipt is required unless --start and --length are given")
        start, length = section_window(json.load(open(a.receipt, encoding="utf-8")),
                                       a.section, a.pad)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    cut(a.video, a.out, start, length)
    info = probe(a.out)
    vs = next(s for s in info["streams"] if s["codec_type"] == "video")
    dur = float(info["format"]["duration"])
    print(f"{a.out}  {dur:.1f}s  {vs['width']}x{vs['height']}")
    if dur > 60.0:
        print("WARNING: over 60s is not a Short", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
