#!/usr/bin/env python3
"""A build must survive Wikimedia's rate limit, and must ask for a thumbnail.

Measured 2026-12-23: upload.wikimedia.org answered this sandbox with 429 on request three of
a sixteen-image spec, and the message asked for "thumbnail images in sizes listed". The build
fetched 5-8 MB originals -- ~100 MB per render, single attempt -- after already spending the
gTTS time, so one 429 threw the whole run away.

The transport is stubbed (no network in a test): the assertions are on the real fetch() and
thumb_url() code paths in af_longform_build.py, which is what the runner executes.

    python3 scripts/test_af_image_fetch.py
"""
from __future__ import annotations

import importlib.util
import io
import os
import sys
import tempfile
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("b", os.path.join(HERE, "af_longform_build.py"))
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


ORIG = ("https://upload.wikimedia.org/wikipedia/commons/2/22/"
        "104_Ramakien_Murals_%289148225737%29.jpg")

# 1. thumb_url rewrites a Commons original and leaves everything else alone.
#    3840 is a size upload.wikimedia.org actually lists; 2560 was refused with HTTP 400
#    (measured 2026-12-27), which sent every build back to the multi-megabyte originals.
check(build.thumb_url(ORIG) ==
      ("https://upload.wikimedia.org/wikipedia/commons/thumb/2/22/"
       "104_Ramakien_Murals_%289148225737%29.jpg/3840px-104_Ramakien_Murals_%289148225737%29.jpg"),
      "a Commons original becomes a 3840px thumb")
check(build.thumb_url("https://example.com/a/b.jpg") == "https://example.com/a/b.jpg",
      "a non-Commons url is untouched")
check(build.thumb_url(build.thumb_url(ORIG)) == build.thumb_url(ORIG),
      "an already-thumbnailed url is not rewritten twice")
# The Commons API appends utm_* to every url it returns; a build that ignores the query
# downloads 5-24 MB originals (measured 2026-12-27: 23.8 MB for one ramakien_17 picture).
check(build.thumb_url(ORIG + "?utm_source=commons.wikimedia.org&utm_content=original") ==
      build.thumb_url(ORIG),
      "a Commons url carrying the api's utm query still becomes a thumb")

# 2. fetch retries a 429 and succeeds on the next attempt.
attempts: list[str] = []


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_factory(fail_first: int):
    def opener(req, timeout=None):
        attempts.append(req.full_url)
        if len(attempts) <= fail_first:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests",
                                         {"Retry-After": "0"}, None)
        return FakeResp(b"JPEGDATA")
    return opener


real_open, real_sleep = build.urllib.request.urlopen, build.time.sleep
try:
    build.urllib.request.urlopen = opener_factory(2)
    build.time.sleep = lambda s: None
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "x.img")
        build.fetch("https://example.com/x.jpg", p)
        check(open(p, "rb").read() == b"JPEGDATA",
              "fetch returns the bytes after two 429s (3 attempts)")
        check(len(attempts) == 3, f"fetch made {len(attempts)} attempts for 2 refusals")

    # 3. A 404 is not retried: a wrong url must fail fast, not sleep five times.
    attempts.clear()

    def opener_404(req, timeout=None):
        attempts.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
    build.urllib.request.urlopen = opener_404
    try:
        build.fetch("https://example.com/missing.jpg", "/tmp/never.img")
        check(False, "a 404 must raise")
    except SystemExit:
        check(len(attempts) == 1, f"a 404 is not retried ({len(attempts)} attempt)")
finally:
    build.urllib.request.urlopen = real_open
    build.time.sleep = real_sleep

print()
if failures:
    print(f"FAILED ({len(failures)} failures)")
    sys.exit(1)
print("PASS: the build asks for thumbnails and survives a rate limit")
