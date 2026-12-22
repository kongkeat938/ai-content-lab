#!/usr/bin/env python3
"""A description carrying '<' or '>' never reaches YouTube.

ramakien_10 (run 51066455737) rendered, passed the review gate, and then died at upload:
`HttpError 400 ... "The request metadata specifies an invalid video description."` The
credits block had copied a Commons author field that a scraper had cut at 80 characters
mid-tag -- `<a rel="nofollow" ... href="https://www.flickr.com/people/6433` -- so there was
no closing '>' for the tag regex to match and the markup went into snippet.description.

    python3 scripts/test_description_markup.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import add_release_to_manifest as arm  # noqa: E402
import attribution  # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


TRUNCATED = '<a rel="nofollow" class="external text" href="https://www.flickr.com/people/6433'


def spec_dir(artist: str) -> str:
    d = tempfile.mkdtemp()
    spec = {"title": "ทดสอบ", "sections": [
        {"caption": "ก", "text": "ข" * 200,
         "images": [{"title": "File:a.jpg", "license": "CC BY 2.0", "artist": artist,
                     "page": "https://commons.wikimedia.org/wiki/File:a.jpg",
                     "url": "https://upload.wikimedia.org/a.jpg"}]}]}
    with open(os.path.join(d, "spec.json"), "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False)
    return d


def main() -> int:
    check(attribution.artist_name(TRUNCATED) == "ไม่ทราบผู้สร้าง",
          "a truncated tag yields no name, not the markup")
    check(attribution.artist_name('<a href="x">ช่างภาพ</a>') == "ช่างภาพ",
          "a complete tag still yields its text")
    check(attribution.artist_name("ช่างภาพ") == "ช่างภาพ", "a plain name is untouched")

    out = arm.story_description("หัวข้อ", 10, spec_dir(TRUNCATED))
    check("<" not in out and ">" not in out, "the description carries no angle bracket")
    check("ไม่ทราบผู้สร้าง" in out, "the credit names the author as unknown instead")
    check(len(out) <= 5000, f"the description fits YouTube's 5000-character cap ({len(out)})")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
