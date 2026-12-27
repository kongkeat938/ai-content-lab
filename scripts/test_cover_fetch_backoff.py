#!/usr/bin/env python3
"""A 429 from Wikimedia must not kill a build, and must not ship a stock cover.

Measured 2026-12-27: the PCSEV build died with "HTTP Error 429" straight out of
urlopen inside cover_from_spec -- no second attempt, no thumbnail URL -- after the
narration had already been spoken. The same 429 was documented on 2026-12-23 with
its remedy (ask for a listed thumbnail size), so both halves are guarded here: the
retry, the thumbnail URL, and the honest skip when the fetch keeps failing.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import add_release_to_manifest as arm  # noqa: E402

failures = 0


def check(ok: bool, what: str) -> None:
    global failures
    print(("ok   " if ok else "FAIL ") + what)
    failures += 0 if ok else 1


class Fake:
    def __init__(self, codes: list[int]) -> None:
        self.codes = list(codes)
        self.urls: list[str] = []

    def urlopen(self, req, timeout=None):
        url = getattr(req, "full_url", str(req))
        self.urls.append(url)
        code = self.codes.pop(0) if self.codes else 200
        if code != 200:
            raise urllib.error.HTTPError(url, code, "Too Many Requests",
                                         {"Retry-After": "0"}, None)
        return io.BytesIO(b"x" * 40000)


ORIGINAL = "https://upload.wikimedia.org/wikipedia/commons/a/ab/Mural.jpg"


def spec_file() -> str:
    fh = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump({"sections": [{"images": [{"url": ORIGINAL}]}]}, fh)
    fh.close()
    return fh.name


def main() -> int:
    real_open, real_sleep = urllib.request.urlopen, arm.time.sleep
    arm.time.sleep = lambda _s: None
    key = "test_cover_backoff_tmp"
    out = os.path.join(arm.ROOT, "work", "covers", f"{key}.jpg")
    spec = spec_file()
    try:
        if os.path.exists(out):
            os.remove(out)

        # Two 429s, then the file: the retry must carry the build.
        fake = Fake([429, 429, 200])
        urllib.request.urlopen = fake.urlopen
        got = arm.cover_from_spec(spec, key)
        check(bool(got) and os.path.exists(got) and os.path.getsize(got) > 20000,
              "a 429 twice then success still produces the cover")
        check(len(fake.urls) == 3, f"it retried twice before succeeding ({len(fake.urls)} tries)")
        check(all("/thumb/" in u for u in fake.urls),
              "the request asks for a listed thumbnail, not the multi-MB original")

        # Always 429: skip, do not raise -- the caller keeps the current thumbnail.
        if os.path.exists(out):
            os.remove(out)
        fake = Fake([429, 429, 429, 429])
        urllib.request.urlopen = fake.urlopen
        got = arm.cover_from_spec(spec, key)
        check(got == "", "a permanent 429 returns '' (the video keeps its thumbnail)")
        check(len(fake.urls) == 4, f"it gave up after the 4th attempt ({len(fake.urls)})")
        check(not os.path.exists(out), "a failed fetch leaves no half-written cover")

        # A 404 is not retried: it will not heal, and four tries only slow the build.
        fake = Fake([404])
        urllib.request.urlopen = fake.urlopen
        got = arm.cover_from_spec(spec, key)
        check(got == "" and len(fake.urls) == 1, "a 404 is not retried")
    finally:
        urllib.request.urlopen, arm.time.sleep = real_open, real_sleep
        for path in (spec, out):
            if os.path.exists(path):
                os.remove(path)

    print(("PASS" if not failures else f"FAIL -- {failures}") +
          ": the cover fetch backs off, asks for a thumb, and skips honestly")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
