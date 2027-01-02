#!/usr/bin/env python3
"""A section with no licensed image stops the build; it never borrows stock art.

Measured 2027-01-02: the ch4 art library still holds ten Flickr photos from the bedtime era -- "old
photo frame table", "warm sunlight window", "cozy home kitchen". The long-form builder holds a
section for exactly its own narration and loops over `sec["images"]`, so an empty list produced a
section with no shot at all: the video came out short, nothing failed, and the only way to notice
was to watch it. Padding that gap with the nearest local photo would be worse: a kitchen photo under
a Ramakien narration reads as a spam upload.

    python3 scripts/test_af_longform_no_stock_fallback.py   # exit 0 = a missing image fails the build
"""
from __future__ import annotations

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load():
    path = os.path.join(HERE, "af_longform_build.py")
    spec = importlib.util.spec_from_file_location("af_longform_build", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    b = _load()
    fails = []

    b.require_images([{"images": [{"url": "https://example.invalid/a.jpg"}], "text": "ok"}])

    for bad in ([{"images": [], "caption": "บทนำ"}],
                [{"images": [{"url": "u"}]}, {"text": "no images key"}]):
        try:
            b.require_images(bad)
            fails.append(f"a section without an image was accepted: {bad}")
        except SystemExit:
            pass

    with open(os.path.join(HERE, "af_longform_build.py"), encoding="utf-8") as fh:
        src = fh.read()
    if "assets/art" in src:
        fails.append("af_longform_build.py references assets/art, the bedtime stock library")

    for f in fails:
        print(f"FAIL: {f}")
    print(f"{len(fails)} failure(s)" if fails else "OK: a missing image fails the build")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
