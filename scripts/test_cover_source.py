"""A long-form cover is built on the build's own art, not the repo stock photo.

Measured 2026-12-05 on the two videos scheduled for 2026-12-06: both covers were
the same candle photo from assets/images/img00_00.jpg, because neither rail passed
--image and the builder silently took its default. K's rule is no two videos share
an image, so the fallback chain is now: given path, the build's own
work/night/source.jpg, then the stock photo.
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import add_release_to_manifest as A  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def main() -> int:
    real_root = A.ROOT
    with tempfile.TemporaryDirectory() as tmp:
        A.ROOT = tmp
        os.makedirs(os.path.join(tmp, "work", "night"))
        os.makedirs(os.path.join(tmp, "assets", "images"))
        stock = os.path.join(tmp, "assets", "images", "img00_00.jpg")
        build = os.path.join(tmp, "work", "night", "source.jpg")
        open(stock, "wb").write(b"stock")
        open(build, "wb").write(b"build")
        try:
            check(A.cover_source("") == build,
                  "the build's own art wins over the stock photo")
            check(A.cover_source("does/not/exist.jpg") == build,
                  "a missing --image falls back to the build's art, not to stock")
            check(A.cover_source(stock) == stock, "an explicit existing image is used")
            os.remove(build)
            check(A.cover_source("") == stock,
                  "with no build art the stock photo is the last resort")
            os.remove(stock)
            check(A.cover_source("") == "",
                  "with no image at all the cover is skipped, never invented")
        finally:
            A.ROOT = real_root

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)} failure(s))")
        return 1
    print("PASS: covers come from the build's own picture")
    return 0


if __name__ == "__main__":
    sys.exit(main())
