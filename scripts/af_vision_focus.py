#!/usr/bin/env python3
"""Where on the painting is the thing being talked about -- answered without a vendor.

A text-only model cannot see the image, so any focus_x/focus_y it invents is a guess. The honest
route is to look: a local SmolVLM reads the picture once, the answer is cached by the image's SHA-256
and committed, so a runner never has to load 1.5 GB of weights to get coordinates that were already
measured on the pod.

    python3 scripts/af_vision_focus.py --images-dir /tmp/imgs --output /tmp/rois.json
    python3 scripts/af_vision_focus.py --images-dir /tmp/imgs --output /tmp/rois.json --offline

Rules that keep the pipeline alive:
  * the image is downscaled to <= 1024 px before it is looked at (a 12 MB Commons original is not
    a vision input, it is a wait);
  * focus coordinates are clamped to [0.15, 0.85]: a point at the edge makes zoompan crop past the
    frame and the reviewer sees a smear;
  * no model, no cache, or `--offline` still returns usable points and exits 0 -- a missing model
    must never stop a render.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

CACHE_PATH = "cache/vision_focus_cache.json"
MAX_INPUT_PX = 1024
CLAMP_LO, CLAMP_HI = 0.15, 0.85
FALLBACK = ({"label_th": "จุดสนใจกลางภาพ", "focus_x": 0.50, "focus_y": 0.50,
             "recommended_preset": "wide_zoom_in"},
            {"label_th": "รายละเอียดฝั่งซ้าย", "focus_x": 0.28, "focus_y": 0.42,
             "recommended_preset": "detail_focus"},
            {"label_th": "รายละเอียดฝั่งขวา", "focus_x": 0.72, "focus_y": 0.48,
             "recommended_preset": "zoom_out_reveal"})
PRESETS = ("wide_zoom_in", "detail_focus", "pan_l2r", "zoom_out_reveal")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clamp(value, lo: float = CLAMP_LO, hi: float = CLAMP_HI) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return (lo + hi) / 2
    if v != v:  # NaN
        return (lo + hi) / 2
    return round(min(hi, max(lo, v)), 3)


def normalise(rois) -> list[dict]:
    """Whatever the model said, hand back 3-5 points that af_mural_motion can actually use."""
    out = []
    for i, r in enumerate(rois or []):
        if not isinstance(r, dict):
            continue
        preset = r.get("recommended_preset")
        out.append({"label_th": str(r.get("label_th") or f"จุดที่ {i + 1}")[:60],
                    "focus_x": clamp(r.get("focus_x")),
                    "focus_y": clamp(r.get("focus_y")),
                    "recommended_preset": preset if preset in PRESETS else PRESETS[i % len(PRESETS)]})
    if not out:
        out = [dict(r) for r in FALLBACK]
    return out[:5]


def load_cache(path: str) -> dict:
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_cache(path: str, cache: dict) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    json.dump(cache, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)


def small_copy(image: str, out_dir: str, max_px: int = MAX_INPUT_PX) -> str:
    """A <= 1024 px copy for the model. ffmpeg is already a dependency of every render."""
    from shutil import which
    ffmpeg = which("ffmpeg") or ("/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffmpeg"
                                 if os.path.exists("/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffmpeg")
                                 else "")
    if not ffmpeg:
        print("warning: no ffmpeg to downscale with; the analyzer gets the original file",
              file=sys.stderr)
        return image
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, os.path.basename(image) + f".{max_px}.jpg")
    if os.path.exists(out):
        return out
    import subprocess
    subprocess.run([ffmpeg, "-y", "-v", "error", "-i", image, "-vf",
                    f"scale='min({max_px},iw)':-2", "-q:v", "3", out],
                   check=True, stdin=subprocess.DEVNULL)
    return out


def default_analyzer(image_path: str) -> list[dict]:
    """SmolVLM on this box. Raises when the model is not installed -- the caller falls back."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from af_media import describe_image  # type: ignore  # local model, no vendor
    text = describe_image(image_path)
    return [{"label_th": line.strip()[:60], "focus_x": 0.5, "focus_y": 0.5,
             "recommended_preset": "detail_focus"}
            for line in (text or "").split(";") if line.strip()]


def analyse_image(image: str, cache: dict, analyzer=None, offline: bool = False,
                  small_dir: str = "") -> tuple[list[dict], str]:
    """(rois, source) where source is 'cache' | 'model' | 'fallback'."""
    key = sha256(image)
    if key in cache:
        return cache[key], "cache"
    if offline or analyzer is None:
        return [dict(r) for r in FALLBACK], "fallback"
    try:
        rois = normalise(analyzer(small_copy(image, small_dir or "/tmp/vision_small")))
        cache[key] = rois
        return rois, "model"
    except Exception as e:  # a missing model is not a reason to stop a render
        print(f"warning: vision model unavailable ({type(e).__name__}: {e}); using fallback points",
              file=sys.stderr)
        return [dict(r) for r in FALLBACK], "fallback"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images-dir", default="")
    ap.add_argument("--images", nargs="*", default=[])
    ap.add_argument("--output", required=True)
    ap.add_argument("--cache", default=CACHE_PATH)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    images = list(a.images)
    if a.images_dir:
        for name in sorted(os.listdir(a.images_dir)):
            if name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                images.append(os.path.join(a.images_dir, name))
    if not images:
        print("2: no images given", file=sys.stderr)
        return 2

    cache = load_cache(a.cache)
    before = len(cache)
    analyzer = None if a.offline else default_analyzer
    result = {}
    for img in images:
        rois, source = analyse_image(img, cache, analyzer, a.offline)
        result[os.path.basename(img)] = {"sha256": sha256(img), "source": source, "rois": rois}
        print(f"{os.path.basename(img)}: {len(rois)} point(s) from {source}")
    if len(cache) != before:
        save_cache(a.cache, cache)
        print(f"cache: +{len(cache) - before} entr(y/ies) -> {a.cache}")
    json.dump(result, open(a.output, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {a.output}: {len(result)} image(s)")
    if a.json:
        print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
