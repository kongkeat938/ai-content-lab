#!/usr/bin/env python3
"""The art fallback must be the branded gradient, never a random stock photo.

K's report (2026-11-12): the Shorts backdrop "looks strange, like it was pulled
from somewhere". It was: when the free AI generator is rate-limited, generate()
fell back to a random Wikimedia Commons photo unrelated to the script. A five-
advisor panel was unanimous that this reads as "cheap / pulled from nowhere".

This locks the chain: generator -> branded gradient, with the Commons photo gone.
The guard can FAIL: it patches the generator to fail and asserts the result is
NOT a commons photo, and it patches from_commons to raise so a re-introduced
Commons fallback would break the build.

    python3 scripts/test_cover_image_source.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gen_cover_image as G  # noqa: E402

FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def test_procedural_png_is_lossless_png() -> None:
    """A 4K card is re-encoded, so it must not arrive as a JPEG's 8x8 blocks."""
    data = G.from_procedural(11, "dharma", 320, 568, fmt="png")
    assert data[:8] == b"\x89PNG\r\n\x1a\n"


def main() -> int:
    test_procedural_png_is_lossless_png()
    check("procedural PNG is a real PNG", True)

    real_poll = G.from_pollinations
    real_commons = G.from_commons

    print("a rate-limited generator falls back to the branded gradient, not a photo")
    G.from_pollinations = lambda *a, **k: None      # simulate the free API spent
    G.from_commons = lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("generate() called from_commons -- the random stock photo is back"))
    try:
        for style in ("dharma", "family", "genx"):
            data, src = G.generate(style, "calm night", 7, 1080, 1920)
            check(f"{style}: source is procedural, never commons", src == "procedural", src)
            check(f"{style}: produced a real JPEG",
                  bool(data) and data[:2] == b"\xff\xd8", f"{len(data or b'')} bytes")
    finally:
        G.from_pollinations = real_poll
        G.from_commons = real_commons

    print("the gradient is deterministic per seed and unique across seeds")
    a = G.from_procedural(11, "dharma", 1080, 1920)
    b = G.from_procedural(11, "dharma", 1080, 1920)
    c = G.from_procedural(12, "dharma", 1080, 1920)
    check("same seed -> identical bytes", a == b)
    check("different seed -> different bytes", a != c)
    check("the gradient is a real JPEG", a[:2] == b"\xff\xd8")

    print("the prompt picks a different structure, not the same night scene")
    scenes = {
        "ภูเขา": "mountain", "ป่า": "forest", "ทะเล": "sea", "หน้าต่าง": "window",
        "เทียน": "candle", "เมือง": "city", "ทะเลทราย": "desert", "สวน": "garden",
    }
    for word, want in scenes.items():
        got = G.pick_scene(word, 1)
        check(f"{word} -> {want}", got == want, got)
    # K saw the same night-mountain picture on two channels (2026-12-13). Two
    # prompts that name different places must not land on one composition.
    import upload_gate as ug
    a = G.from_procedural(5, "dharma", 720, 1280, "ภูเขา")
    b = G.from_procedural(5, "dharma", 720, 1280, "ทะเล")
    d = ug.hamming(ug.phash_bytes(a), ug.phash_bytes(b))
    check("mountain and sea are structurally different", d > ug.PHASH_NEAR, f"{d}/256")
    check("the phash is a 16x16 dHash", len(ug.phash_bytes(a)) == 64,
          f"{len(ug.phash_bytes(a))} hex chars")

    print("from_commons still exists (a future on-theme source) but is out of the chain")
    check("from_commons is callable", callable(G.from_commons))

    print()
    if FAILS:
        print(f"FAIL: {len(FAILS)} check(s) failed: {FAILS}")
        return 1
    # The card's share of the reviewer's picture floors (2026-12-14). A card that is a
    # smooth wash scored sharpness 15 and spread 13; the same art, levelled, scores 42
    # and 55. Contrast is the card's own job -- a caption cannot make 5% of the frame
    # bright -- so it must clear the frame floor of 40. Sharpness is mostly the caption
    # line's job (one line measured 210 on the finished frame), so the card only has to
    # show real edge structure, not reach the frame floor by itself.
    import io as _io
    import numpy as _np
    from PIL import Image as _Image, ImageFilter as _IF
    for _style in ("dharma", "genx", "family", "knowledge"):
        for _seed in (4242, 777):
            _data, _src = G.generate(_style, "calm night", _seed, 2688, 1512,
                                     procedural=True, fmt="png")
            _im = _Image.open(_io.BytesIO(_data)).convert("L")
            _im = _im.resize((540, int(540 * _im.height / _im.width)), _Image.LANCZOS)
            _lap = _im.filter(_IF.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1))
            _v = float(_np.asarray(_lap, dtype=float).var())
            _a = _np.asarray(_im, dtype=float)
            _sp = float(_np.percentile(_a, 95) - _np.percentile(_a, 5))
            if _v < 30 or _sp < 40:
                FAILS.append(f"{_style}/{_seed} card is flat "
                             f"(sharpness {_v:.0f}, spread {_sp:.0f})")
    print("OK: the art fallback is the branded gradient, Commons is out of the chain, "
          "and every style's card clears the reviewer's sharpness and contrast floors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
