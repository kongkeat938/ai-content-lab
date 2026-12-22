#!/usr/bin/env python3
"""A description that carries markup is refused by YouTube, so it must never be sent.

Measured 2026-12-22: run 51066455737 built and passed every gate, then videos.insert
answered 400 "invalidDescription" -- a Commons artist field had been stored as
`<a rel="nofollow" class="external text" href=...>` (truncated at 80 characters when
it was scraped, so the tag had no closing `>`), and YouTube refuses `<` and `>` in a
description. The upload is the last moment the mistake can be caught for free.

    python3 scripts/test_description_clean.py
"""
from __future__ import annotations

import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import attribution  # noqa: E402
import publish_batch  # noqa: E402

fails = []


def check(ok: bool, what: str) -> None:
    if ok:
        print(f"ok   {what}")
    else:
        print(f"FAIL {what}")
        fails.append(what)


def main() -> int:
    dirty = ('ภาพทุกภาพ — <a rel="nofollow" class="external text" '
             'href="https://www.flickr.com/people/6433">Photo Dharma</a> — CC BY 2.0')
    out = publish_batch.clean_description(dirty)
    check("<" not in out and ">" not in out, "a complete <a> element is removed")
    check("Photo Dharma" in out, "the element's text survives")

    cut = ('- a rel="nofollow" class="external text" href="https://www.flickr.com/'
           'people/6433 — CC BY 2.0 — 5 ภาพ')
    out = publish_batch.clean_description(cut)
    check("<" not in out and ">" not in out, "an unterminated tag remnant leaves no bracket")

    check(publish_batch.clean_description("ก &amp; ข &quot;ค&quot;") == 'ก & ข "ค"',
          "entities are decoded, not left as &amp;")

    long = "ก" * 4000 + "🔥" * 1000
    units = len(publish_batch.clean_description(long).encode("utf-16-le")) // 2
    check(units <= 5000, f"the cap counts UTF-16 units, not characters (got {units})")

    # The upload path must be the one that cleans: a helper nobody calls proves nothing.
    src = open(os.path.join(HERE, "publish_batch.py"), encoding="utf-8").read()
    check('"description": clean_description(' in src,
          "publish_batch sends the cleaned description")

    check(attribution.artist_name('<a rel="nofollow" href="x') == "ไม่ทราบผู้สร้าง",
          "a truncated <a> with no name falls back to ไม่ทราบผู้สร้าง")
    check("<" not in attribution.artist_name('<a rel="nofollow" href="x">Photo</a>'),
          "artist_name never returns markup")

    # Every manifest we ship: nothing ready may carry markup into an upload.
    bad = []
    for path in sorted(glob.glob(os.path.join(ROOT, "content", "*_publish.json"))):
        try:
            man = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for v in man.get("videos", []):
            d = v.get("description") or ""
            if "<" in d or ">" in d:
                bad.append(f"{os.path.basename(path)}:{v.get('key')}")
    check(not bad, f"no shipped description carries markup ({bad[:3] or 'none'})")

    print(("PASS: " if not fails else "FAILED: ") + f"{len(fails)} problem(s)")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
