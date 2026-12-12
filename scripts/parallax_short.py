"""Parallax short: real depth-layered camera move, not a blurred zoom.

A single flat photo is split into a far and a near layer by a smooth depth
proxy, and each layer is displaced by a different amount as the virtual camera
dollies in. Nearer pixels travel further, so foreground slides against the
background (parallax) and the near layer occludes the far one.

    python3 scripts/parallax_short.py --image x.jpg --out out/p.mp4 --size 1080x1920 --seconds 8
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter


def load(path: str, w: int, h: int) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    s = max(w / im.width, h / im.height) * 1.25
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return np.asarray(im.crop((l, t, l + w, t + h)), dtype=np.float32) / 255.0


def depth_proxy(rgb: np.ndarray) -> np.ndarray:
    """0 = near, 1 = far.

    Sky is bright and at the top, ground is darker and at the bottom; blending
    the vertical prior with luminance gives a smooth field that behaves like a
    depth map for landscape photography (which is what the clips use).
    """
    h, w, _ = rgb.shape
    lum = rgb.mean(axis=2)
    lum = np.asarray(Image.fromarray((lum * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(radius=max(w, h) / 60)), dtype=np.float32) / 255.0
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    vertical = 1.0 - yy
    d = 0.6 * vertical + 0.4 * lum
    d = (d - d.min()) / (d.max() - d.min() + 1e-6)
    return np.asarray(Image.fromarray((d * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(radius=max(w, h) / 80)), dtype=np.float32) / 255.0


def warp(rgb: np.ndarray, zoom: float, pan: np.ndarray, depth: np.ndarray,
         strength: float) -> np.ndarray:
    h, w, _ = rgb.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w / 2.0, h / 2.0
    # Near pixels (depth 0) move most, far pixels barely move.
    k = strength * (1.0 - depth) + 0.15
    sx = cx + (xs - cx) / (1.0 + (zoom - 1.0) * k) + pan[0] * k
    sy = cy + (ys - cy) / (1.0 + (zoom - 1.0) * k) + pan[1] * k
    sx = np.clip(sx, 0, w - 1).astype(np.int32)
    sy = np.clip(sy, 0, h - 1).astype(np.int32)
    return rgb[sy, sx]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", default="out/parallax.mp4")
    ap.add_argument("--size", default="1080x1920")
    ap.add_argument("--seconds", type=float, default=8.0)
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split("x"))
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)

    rgb = load(a.image, w, h)
    depth = depth_proxy(rgb)
    far = np.where(depth[..., None] > 0.55, rgb, rgb * 0.92)
    near = np.where(depth[..., None] <= 0.55, rgb, 0.0)

    n = int(a.seconds * a.fps)
    tmp = os.path.join(os.path.dirname(a.out) or ".", "_pframes")
    os.makedirs(tmp, exist_ok=True)
    for i in range(n):
        t = i / max(1, n - 1)
        zoom = 1.0 + 0.10 * t
        pan = np.array([w * 0.012 * np.sin(t * 2.2), -h * 0.010 * t], dtype=np.float32)
        bg = warp(rgb, zoom, pan, np.ones_like(depth) * 0.9, 0.0)
        fg = warp(rgb, zoom * 1.06, pan * 2.6, depth, 1.0)
        mask = warp(depth[..., None].repeat(3, axis=2), zoom * 1.06, pan * 2.6, depth, 1.0)[..., 0]
        alpha = np.clip((0.55 - mask) * 6.0, 0.0, 1.0)[..., None]
        frame = bg * (1 - alpha) + fg * alpha
        Image.fromarray((np.clip(frame, 0, 1) * 255).astype(np.uint8)).save(
            os.path.join(tmp, f"{i:05d}.png"))

    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(a.fps),
                    "-i", os.path.join(tmp, "%05d.png"), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "16", a.out], check=True,
                   stdin=subprocess.DEVNULL)
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
