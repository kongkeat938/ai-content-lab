#!/usr/bin/env python3
"""The hourly view meter must not go red for one 503 from YouTube's feed.

Measured 2026-12-15: the 04:16 and 07:28 UTC runs died with
"channel feed: http 503" and the 07:30 run read the same feed fine. A transient
edge error is not a broken rail, and a meter that reports "unreadable" as zero is
worse than a red run -- so the feed is retried, the Data API is the fallback, and
when neither answers the run says BLIND (exit 2) instead of pretending.

    python3 scripts/test_af_hourly_watch.py     # exit 0 = the fallback works
"""
from __future__ import annotations

import os
import sys
import tempfile
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import af_hourly_watch as A  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    if not ok:
        FAILS.append(f"{name} -- {detail}")
    print(("PASS " if ok else "FAIL ") + name + (f" -- {detail}" if detail and not ok else ""))


def http_503(url, *a, **k):
    raise urllib.error.HTTPError(url, 503, "Service Unavailable", {}, None)


def main() -> int:
    real_open, real_sleep = A.urllib.request.urlopen, A.time.sleep
    calls: list[str] = []

    def counting_503(url, *a, **k):
        calls.append(url)
        http_503(url)

    try:
        A.urllib.request.urlopen = counting_503
        A.time.sleep = lambda *a, **k: None
        ids = A.channel_videos()
    finally:
        A.urllib.request.urlopen, A.time.sleep = real_open, real_sleep
    check("a 503 feed returns no ids instead of crashing", ids == [], str(ids))
    check("the feed is retried more than once before giving up", len(calls) >= 3, str(len(calls)))

    # main(): feed dead, API alive -> the run records the views.
    real = (A.channel_videos, A.channel_videos_api, A.views, A.OUT)
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "hourly.jsonl")
        try:
            A.channel_videos = lambda: []
            A.channel_videos_api = lambda: ["vidA", "vidB"]
            A.views = lambda vid: {"vidA": 10, "vidB": 5}[vid]
            A.OUT = out
            rc = A.main()
            body = open(out, encoding="utf-8").read() if os.path.exists(out) else ""
        finally:
            A.channel_videos, A.channel_videos_api, A.views, A.OUT = real
        check("the Data API fallback keeps the meter alive", rc == 0, f"rc={rc}")
        check("both videos were written from the fallback", body.count("\n") == 2, body)

    # main(): neither source answers -> BLIND, and no file is written.
    real = (A.channel_videos, A.channel_videos_api, A.OUT)
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "hourly.jsonl")
        try:
            A.channel_videos = lambda: []
            A.channel_videos_api = lambda: []
            A.OUT = out
            rc = A.main()
            wrote = os.path.exists(out)
        finally:
            A.channel_videos, A.channel_videos_api, A.OUT = real
        check("unreadable is BLIND (exit 2), not a silent zero", rc == 2, f"rc={rc}")
        check("a blind run writes no line", not wrote)

    for f in FAILS:
        print("FAIL:", f)
    print(f"\n{'OK test_af_hourly_watch' if not FAILS else 'FAILED test_af_hourly_watch'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
