#!/usr/bin/env python3
"""A mural must not be stretched to fill the frame.

Measured 2027-01-02 with a test circle: base_image cover-fitted to PAN_W x H (5184x2160, 2.4:1) and
the ffmpeg filter then scaled that whole canvas to 3840x2160. Any source that was not already 2.4:1
came out stretched -- 1.65x wider than tall for a square mural panel, 1.33x for a 4:3 one. The default
build path is `--shot-sec 0`, so this was the shape every scheduled long-form used.

The canvas is now 16:9 (PAN_W x PAN_H) and centre-cropped, so the scale is 1:1 and the crop lands
where the mural's subject is (the Benyaki panel's fire and figures sit exactly in it).

    python3 scripts/test_af_longform_no_stretch.py   # exit 0 = every source keeps its proportions
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load():
    path = os.path.join(HERE, "af_longform_build.py")
    spec = importlib.util.spec_from_file_location("af_longform_build", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def circle_ratio(mod, w: int, h: int, tmp: str) -> float:
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    r = min(w, h) // 6                      # small enough that the 16:9 crop cannot clip it
    d.ellipse([w // 2 - r, h // 2 - r, w // 2 + r, h // 2 + r], outline="black", width=max(3, r // 30))
    src, dst = os.path.join(tmp, "in.jpg"), os.path.join(tmp, "out.jpg")
    im.save(src, "JPEG", quality=95)
    mod.base_image(src, dst)
    out = Image.open(dst).resize((mod.W, mod.H), Image.LANCZOS)
    px = out.load()
    xs, ys = [], []
    for y in range(0, mod.H, 3):
        for x in range(0, mod.W, 3):
            if sum(px[x, y]) < 300:
                xs.append(x)
                ys.append(y)
    if not xs or not ys:
        return 0.0
    return (max(xs) - min(xs)) / max(1, max(ys) - min(ys))


def main() -> int:
    mod = _load()
    fails = []

    if abs(mod.PAN_W / mod.PAN_H - mod.W / mod.H) > 0.01:
        fails.append(f"the pan canvas is {mod.PAN_W}x{mod.PAN_H}, not {mod.W}x{mod.H}")

    with tempfile.TemporaryDirectory() as tmp:
        for label, (w, h) in {"square": (3688, 3416), "4:3": (4160, 3120),
                              "16:9": (3840, 2160), "wide": (7796, 5940)}.items():
            ratio = circle_ratio(mod, w, h, tmp)
            if abs(ratio - 1.0) > 0.06:
                fails.append(f"{label} {w}x{h}: a circle came out {ratio:.2f} (1.00 = true circle)")

    for f in fails:
        print(f"FAIL: {f}")
    print(f"{len(fails)} failure(s)" if fails else "OK: no source is stretched")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
