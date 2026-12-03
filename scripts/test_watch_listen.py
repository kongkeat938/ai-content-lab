#!/usr/bin/env python3
"""Nobody uploads a clip that was not watched and heard (K, 2026-12-03).

The reviewer itself is a model and its score is not reproducible, so the repeatable part is
tested here: the gate must refuse a missing review, a refusal, a borrowed verdict, a stale
verdict and an unreadable one, and it must allow a fresh PASS for this exact file.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import upload_gate  # noqa: E402


def write(path: str, body: bytes = b"not really a video") -> None:
    with open(path, "wb") as fh:
        fh.write(body)


def review_for(video: str, reviews: str, filename_md5: str | None = None, **overrides) -> str:
    body = {"video": video, "md5": upload_gate.md5_of(video), "verdict": "PASS",
            "recorded_at": "2026-12-03T12:00:00+00:00", "refusals": []}
    body.update(overrides)
    path = os.path.join(reviews, (filename_md5 or body["md5"]) + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(body, fh)
    return path


def main() -> int:
    fails: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        video = os.path.join(td, "clip.mp4")
        write(video)
        reviews = os.path.join(td, "reviews")
        os.makedirs(reviews)

        def check(**kw):
            return upload_gate.review_problems(video, reviews_dir=reviews, **kw)

        # 1. no review at all
        if not check():
            fails.append("a clip with no review was allowed")

        # 2. the reviewer refused
        path = review_for(video, reviews, verdict="REFUSE",
                          refusals=["picture is not moving"])
        if not any("did not pass" in r for r in check()):
            fails.append("a REFUSE verdict was allowed")
        os.remove(path)

        # 3. a verdict borrowed from another file
        path = review_for(video, reviews, md5="0" * 32, filename_md5=upload_gate.md5_of(video))
        if not any("different file" in r for r in check()):
            fails.append("a review for another file was allowed")
        os.remove(path)

        # 4. a stale verdict -- the file may have been re-rendered since
        path = review_for(video, reviews, recorded_at="2020-01-01T00:00:00+00:00")
        if not any("old" in r for r in check()):
            fails.append("a stale review was allowed")
        os.remove(path)

        # 5. no timestamp, and an unreadable file
        path = review_for(video, reviews, recorded_at=None)
        if not any("no timestamp" in r for r in check()):
            fails.append("a review without a timestamp was allowed")
        os.remove(path)
        with open(os.path.join(reviews, upload_gate.md5_of(video) + ".json"), "w") as fh:
            fh.write("{not json")
        if not any("cannot be read" in r for r in check()):
            fails.append("an unreadable review was read as clean")
        os.remove(os.path.join(reviews, upload_gate.md5_of(video) + ".json"))

        # 6. a fresh PASS for this exact file is the only thing that opens the gate
        review_for(video, reviews, recorded_at=upload_gate_now())
        if check():
            fails.append("a fresh PASS was refused: %s" % check())

    for f in fails:
        print("FAIL", f)
    print("OK test_watch_listen" if not fails else "FAILED test_watch_listen")
    return 1 if fails else 0


def upload_gate_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


if __name__ == "__main__":
    sys.exit(main())
