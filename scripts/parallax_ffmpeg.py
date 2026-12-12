"""Depth-layered parallax rendered by ffmpeg (fast enough for 4K).

The flat photo is split by a depth mask into a near and a far plate. Each plate
gets its own camera move: the near plate dollies in faster and drifts further
than the far plate, so foreground slides against background (parallax) and the
near plate occludes the far one. No blur is used to fake depth.

    python3 scripts/parallax_ffmpeg.py --image x.jpg --out out/p.mp4 --size 2160x3840 --seconds 30
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

FFMPEG = os.environ.get("FFMPEG", "ffmpeg")


def depth_mask(path: str, w: int, h: int, out_png: str) -> None:
    im = Image.open(path).convert("RGB")
    s = max(w / im.width, h / im.height) * 1.3
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((l, t, l + w, t + h))
    lum = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(max(w, h) / 60)),
                     dtype=np.float32) / 255.0
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    d = 0.6 * (1.0 - yy) + 0.4 * lum
    d = (d - d.min()) / (d.max() - d.min() + 1e-6)
    near = np.clip((d - 0.45) * 2.6, 0.0, 1.0)
    Image.fromarray((near * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(max(w, h) / 90)).save(out_png)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", default="out/parallax.mp4")
    ap.add_argument("--size", default="2160x3840")
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--audio", default="")
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split("x"))
    outdir = os.path.dirname(a.out) or "."
    os.makedirs(outdir, exist_ok=True)
    mask = os.path.join(outdir, "_depth_mask.png")
    depth_mask(a.image, w, h, mask)

    n = int(a.seconds * a.fps)
    src = f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2}"
    far = f"[0:v]{src},zoompan=z='1+0.22*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={w}x{h}:fps={a.fps}[far]"
    near = (f"[1:v]{src},zoompan=z='1.10+0.55*on/{n}':x='iw/2-(iw/zoom/2)+{int(w * 0.10)}*on/{n}'"
            f":y='ih/2-(ih/zoom/2)-{int(h * 0.05)}*on/{n}':d={n}:s={w}x{h}:fps={a.fps}[near]")
    msk = (f"[2:v]{src},zoompan=z='1.10+0.55*on/{n}':x='iw/2-(iw/zoom/2)+{int(w * 0.10)}*on/{n}'"
           f":y='ih/2-(ih/zoom/2)-{int(h * 0.05)}*on/{n}':d={n}:s={w}x{h}:fps={a.fps},format=gray[mask]")
    fc = f"{far};{near};{msk};[far][near][mask]maskedmerge"

    cmd = [FFMPEG, "-y", "-v", "error", "-i", a.image, "-i", a.image,
           "-i", mask, "-filter_complex", fc, "-r", str(a.fps)]
    if a.audio:
        cmd += ["-i", a.audio, "-map", "0:v:0", "-map", "3:a:0", "-c:a", "aac", "-b:a", "256k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", a.out]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
