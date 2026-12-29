#!/usr/bin/env python3
"""A focus point must be in range, cached by content, and never block a render.

The model is injected, not mocked: `analyse_image(analyzer=...)` is the seam the CLI uses to pass
the real SmolVLM, and these cases pass a two-line function instead, so the cache, clamping and
fallback logic is exercised for real without loading 1.5 GB of weights.
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_vision_focus as V  # noqa: E402


def make_image(path: str, w: int = 300, h: int = 200) -> None:
    """A real PNG with no ffmpeg and no Pillow: the vision cases must run on a bare runner."""
    import struct
    import zlib
    rows = b""
    for y in range(h):
        rows += b"\x00" + bytes([(y * 5) % 256]) * w * 3
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))
    open(path, "wb").write(png)


def test_cache_hit_skips_model_call() -> int:
    d = tempfile.mkdtemp()
    img = os.path.join(d, "mural.png")
    make_image(img)
    cache: dict = {}
    calls = {"n": 0}

    def analyzer(_path):
        calls["n"] += 1
        return [{"label_th": "ยักษ์ขวาล่าง", "focus_x": 0.72, "focus_y": 0.65,
                 "recommended_preset": "detail_focus"}]

    first, src1 = V.analyse_image(img, cache, analyzer)
    second, src2 = V.analyse_image(img, cache, analyzer)
    ok = calls["n"] == 1 and src1 == "model" and src2 == "cache" and first == second
    print(("ok   " if ok else "FAIL ") + f"model called {calls['n']}x, second read from {src2}")
    return 0 if ok else 1


def test_clamps_out_of_bounds_coordinates() -> int:
    rois = V.normalise([{"label_th": "a", "focus_x": -0.2, "focus_y": 1.35},
                        {"label_th": "b", "focus_x": 1.9, "focus_y": -9}])
    ok = all(V.CLAMP_LO <= r["focus_x"] <= V.CLAMP_HI and V.CLAMP_LO <= r["focus_y"] <= V.CLAMP_HI
             for r in rois)
    print(("ok   " if ok else "FAIL ") + f"clamped to {[(r['focus_x'], r['focus_y']) for r in rois]}")
    return 0 if ok else 1


def test_offline_fallback_exits_zero() -> int:
    d = tempfile.mkdtemp()
    img = os.path.join(d, "mural.png")
    make_image(img)
    out = os.path.join(d, "rois.json")
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                     "af_vision_focus.py"),
                        "--images", img, "--output", out, "--offline",
                        "--cache", os.path.join(d, "cache.json")],
                       capture_output=True, text=True)
    data = json.load(open(out)) if os.path.exists(out) else {}
    rois = next(iter(data.values()))["rois"] if data else []
    ok = r.returncode == 0 and len(rois) == 3
    print(("ok   " if ok else "FAIL ") + f"offline exit {r.returncode}, {len(rois)} fallback points")
    return 0 if ok else 1


def test_output_compatible_with_mural_motion() -> int:
    """Every point must be a shot af_mural_motion can plan: a known preset and a focus in range."""
    import af_mural_motion as M
    d = tempfile.mkdtemp()
    img = os.path.join(d, "mural.png")
    make_image(img)
    rois, _ = V.analyse_image(img, {}, None, offline=True)
    bad = []
    for r in rois:
        if r["recommended_preset"] not in V.PRESETS:
            bad.append(r)
            continue
        shot = {"preset": r["recommended_preset"], "seconds": 6.0,
                "focus_x": r["focus_x"], "focus_y": r["focus_y"]}
        vf = M.filter_for(shot, src_w=3840, out_w=1920, out_h=1080)
        if "zoompan" not in vf:
            bad.append(r)
    ok = not bad
    print(("ok   " if ok else "FAIL ") + f"{len(rois)} points all render as a motion shot")
    return 0 if ok else 1


if __name__ == "__main__":
    bad = 0
    bad += test_cache_hit_skips_model_call()
    bad += test_clamps_out_of_bounds_coordinates()
    bad += test_offline_fallback_exits_zero()
    bad += test_output_compatible_with_mural_motion()
    sys.exit(1 if bad else 0)
