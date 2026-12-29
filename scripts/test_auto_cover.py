#!/usr/bin/env python3
"""The auto-cover chain must stop at the right step, and a dry run must spend nothing."""
from __future__ import annotations

import json
import os
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import auto_cover as A  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    if not ok:
        FAILS.append(what)
    print(f"{'ok  ' if ok else 'FAIL'} {what}")


def main() -> int:
    tmp = tempfile.mkdtemp()
    bg = os.path.join(tmp, "bg.jpg")
    Image.new("RGB", (1600, 900), (40, 30, 20)).save(bg, quality=90)

    # the chain must be runnable without touching the repo's real ledgers
    A.QUOTA_LOG = os.path.join(tmp, "quota.jsonl")
    A.ARTIFACTS = os.path.join(tmp, "artifacts.json")
    A.ROOT = tmp

    called = {"set": 0}

    def fake_set(video_id, path, token):
        called["set"] += 1
        return True, "ok"

    A.S.set_thumbnail = fake_set
    A.S.access_token = lambda slug: "stub"

    # 1. dry run: A and B on disk, no upload, a quota line that says zero units
    rc = A.run("AbCdEfGhIjK", "dharma", ["วางลงเถอะ", "คืนนี้พักใจ"], bg, apply=False)
    d = os.path.join(tmp, "work", "covers", "AbCdEfGhIjK")
    check(rc == 0, "a dry run exits 0")
    check(called["set"] == 0, "a dry run never calls thumbnails.set")
    check(os.path.exists(os.path.join(d, "cover_A.jpg"))
          and os.path.exists(os.path.join(d, "cover_B.jpg")), "both variants are kept")
    line = json.loads(open(A.QUOTA_LOG, encoding="utf-8").read().strip().splitlines()[-1])
    check(line["data_units_est"] == 0 and line["data_api_calls"] == 0,
          "the dry run logs 0 units, not 50")

    # 2. apply: exactly one upload, 50 units logged
    rc = A.run("AbCdEfGhIjK", "genx", ["อายุเกิน 40", "ทำไมยิ่งอยากอยู่คนเดียว"], bg, apply=True)
    line = json.loads(open(A.QUOTA_LOG, encoding="utf-8").read().strip().splitlines()[-1])
    check(rc == 0 and called["set"] == 1, "apply uploads exactly once")
    check(line["data_units_est"] == 50, "apply logs the 50 units it spent")

    # 3. a refused word budget aborts BEFORE any upload
    before = called["set"]
    try:
        A.run("AbCdEfGhIjK", "dharma", ["หนึ่ง สอง สาม สี่ ห้า หก"], bg, apply=True)
        check(False, "6 words on dharma aborts the chain")
    except ValueError:
        check(called["set"] == before, "the abort happened before thumbnails.set was reached")

    # 4. a cover over the 2 MB upload limit is refused before the request is built
    big = os.path.join(tmp, "big", "cover_A.jpg")
    os.makedirs(os.path.dirname(big), exist_ok=True)
    noise = Image.frombytes("RGB", (2560, 1440), os.urandom(2560 * 1440 * 3))
    noise.save(big, "JPEG", quality=100)
    check(os.path.getsize(big) >= A.C.MAX_BYTES,
          f"the oversized fixture really is over 2 MB ({os.path.getsize(big) / 1024:.0f} KB)")
    try:
        A._guard("AbCdEfGhIjK", "dharma", big)
        check(False, "a cover over 2 MB is refused")
    except ValueError:
        check(True, "a cover over 2 MB is refused")
    try:
        A._guard("AbCdEfGhIjK", "dharma", os.path.join(d, "raw_bg.jpg"))
        check(False, "the guard refuses a non-cover_A path")
    except ValueError:
        check(True, "the guard refuses a non-cover_A path")

    # 5. a bad video id is refused, not uploaded
    try:
        A._guard("short", "dharma", os.path.join(d, "cover_A.jpg"))
        check(False, "a malformed video id is refused")
    except ValueError:
        check(True, "a malformed video id is refused")

    print(f"\n{'FAILED (' + str(len(FAILS)) + ' failure(s))' if FAILS else 'PASS: 9 checks'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
