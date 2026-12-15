"""One measure of "the same cover picture", shared by the long-form and Shorts tools.

Measured 2026-12-15: an 8x8 mean-abs-diff reads the TEXT (two covers cut from one art piece
but titled differently stay above the threshold) and, for Shorts, read YouTube's 16:9 canvas
rather than the cover. This measure looks at the picture: the 9:16 strip out of the canvas,
a 9px median filter so glyph strokes vanish, 32x32 mean/std normalised, cosine.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter, ImageStat

SAME_BG = 0.95    # cosine at or above this = one picture
DISTINCT = 0.90   # a re-cut must stay under this against every cover kept
DARK = 45.0       # mean luma under this reads as a black poster


def bg_sig(im) -> np.ndarray:
    g = (im.convert("L").resize((270, 480), Image.LANCZOS)
         .filter(ImageFilter.MedianFilter(9)).resize((32, 32), Image.LANCZOS))
    a = np.asarray(g, dtype=np.float32)
    a -= a.mean()
    n = float(np.linalg.norm(a)) or 1.0
    return (a / n).ravel()


def bg_sim(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b)


def luma(im) -> float:
    return float(ImageStat.Stat(im.convert("L")).mean[0])


def cover_of(im):
    """The cover out of YouTube's 16:9 canvas.

    maxresdefault for a Short is the video's own frame with the portrait cover pasted down
    the middle (1280x720, cover 405 wide). Every Shorts cover we cut is 1080x1920, so on a
    16:9 canvas the cover is the centred 9:16 strip; a missing strip just means the centre
    of the frame, which is still the right thing to compare.
    """
    w, h = im.size
    if w / h < 1.6:
        return im
    sw = round(h * 9 / 16)
    left = (w - sw) // 2
    return im.crop((left, 0, left + sw, h)) if left > 0 else im
