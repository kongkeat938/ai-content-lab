#!/usr/bin/env python3
"""The watch-and-listen gate must hold a clip that nobody has watched.

K, 2026-12-03: a clip may only be uploaded after it has been watched and heard. The rule is
enforced by upload_gate.review_problems() reading content/reviews/<md5>.json, which
scripts/watch_listen.py writes. This test locks the four ways that gate can be got around:

  no review at all          -> held
  a review of another file  -> held
  a review that says REFUSE -> held
  a review past its window  -> held
  a matching, fresh PASS    -> allowed

Run: python3 scripts/test_upload_gate_review.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import upload_gate as gate  # noqa: E402


def write_review(reviews: str, digest: str, verdict: str, age_hours: float) -> None:
    when = datetime.now(timezone.utc) - timedelta(hours=age_hours)
    with open(os.path.join(reviews, digest + ".json"), "w", encoding="utf-8") as fh:
        json.dump({"md5": digest, "verdict": verdict,
                   "recorded_at": when.isoformat(timespec="seconds"),
                   "refusals": [] if verdict == "PASS" else ["frozen picture"]}, fh)


def main() -> int:
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        video = os.path.join(tmp, "clip.mp4")
        with open(video, "wb") as fh:
            fh.write(b"not really a video, only the digest matters here")
        digest = hashlib.md5(open(video, "rb").read()).hexdigest()
        reviews = os.path.join(tmp, "reviews")
        os.makedirs(reviews)

        def verdict() -> list[str]:
            return gate.review_problems(video, reviews_dir=reviews)

        # 1. nobody watched it
        if not verdict():
            fails.append("an unwatched clip was allowed through")

        # 2. a review of a different file
        write_review(reviews, "0" * 32, "PASS", 0.1)
        if not verdict():
            fails.append("a review of another file authorised this one")
        os.remove(os.path.join(reviews, "0" * 32 + ".json"))

        # 3. the reviewer said no
        write_review(reviews, digest, "REFUSE", 0.1)
        if not verdict():
            fails.append("a REFUSE verdict was treated as permission")
        os.remove(os.path.join(reviews, digest + ".json"))

        # 4. the verdict is too old to trust
        write_review(reviews, digest, "PASS", gate.REVIEW_MAX_AGE_HOURS + 1)
        if not verdict():
            fails.append("a stale review authorised a clip that may have changed since")

        # 5. a matching, fresh PASS
        write_review(reviews, digest, "PASS", 0.1)
        if verdict():
            fails.append(f"a fresh PASS was refused: {verdict()}")

    for f in fails:
        print("FAIL:", f)
    print("upload gate review: " + ("PASS" if not fails else f"{len(fails)} failure(s)"))
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
