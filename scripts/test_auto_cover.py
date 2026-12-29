#!/usr/bin/env python3
"""The auto-cover chain must stop at the right step, and a dry run must spend nothing.

Five things K asked to see measured (2026-12-29): 0 units on a dry run; the files land in the
final folder only after both variants pass the guard; a wrong pixel size is refused; a path that
is not cover_A.jpg is refused; a refusal happens before thumbnails.set is reached. The network is
stubbed in every case -- no real thumbnails.set is ever called from this file.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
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
    A.ROOT = tmp
    A.QUOTA_LOG = os.path.join(tmp, "quota.jsonl")
    A.ARTIFACTS = os.path.join(tmp, "artifacts.json")

    called = {"set": 0}
    A.S.set_thumbnail = lambda v, p, t: (called.__setitem__("set", called["set"] + 1), (True, "ok"))[1]
    A.S.access_token = lambda slug: "stub"
    covers = os.path.join(tmp, "work", "covers")

    # (1) dry run: files land, no upload, 0 units logged
    rc = A.run("AbCdEfGhIjK", "dharma", ["วางลงเถอะ", "คืนนี้พักใจ"], bg, apply=False)
    final = os.path.join(covers, "AbCdEfGhIjK")
    line = json.loads(open(A.QUOTA_LOG, encoding="utf-8").read().strip().splitlines()[-1])
    check(rc == 0 and called["set"] == 0, "a dry run exits 0 and never calls thumbnails.set")
    check(line["data_units_est"] == 0, "the dry run logs 0 units (not 50)")
    check(os.path.exists(os.path.join(final, "cover_A.jpg"))
          and os.path.exists(os.path.join(final, "cover_B.jpg")), "both variants reach the final folder")
    check(not [d for d in os.listdir(covers) if d.startswith(".staging-")],
          "the staging folder is gone after a clean run")

    # (2) a guard failure must leave the final folder untouched
    before = sorted(os.listdir(final))
    real_guard = A._guard
    A._guard = lambda a, b, v, c: (_ for _ in ()).throw(ValueError("simulated guard refusal"))
    try:
        A.run("ZyXwVuTsRqP", "dharma", ["วางลงเถอะ", "คืนนี้พักใจ"], bg, apply=False)
        check(False, "a guard refusal propagates")
    except ValueError:
        check(True, "a guard refusal propagates")
    A._guard = real_guard
    check(not os.path.exists(os.path.join(covers, "ZyXwVuTsRqP")),
          "nothing lands in the final folder when the guard refuses")
    check(sorted(os.listdir(final)) == before, "the earlier run's files are untouched")
    check(not [d for d in os.listdir(covers) if d.startswith(".staging-")],
          "the staging folder is cleaned after a refusal")

    # (3) wrong pixel size is refused, on either variant
    small = os.path.join(tmp, "small", "cover_A.jpg")
    os.makedirs(os.path.dirname(small), exist_ok=True)
    Image.new("RGB", (640, 360), (10, 10, 10)).save(small)
    good = os.path.join(final, "cover_A.jpg")
    try:
        A._guard(small, os.path.join(final, "cover_B.jpg"), "AbCdEfGhIjK", "dharma")
        check(False, "a 640x360 cover is refused (must be 1280x720)")
    except ValueError as exc:
        check("1280x720" in str(exc), f"a 640x360 cover is refused: {exc}")
    try:
        A._guard(good, small, "AbCdEfGhIjK", "dharma")
        check(False, "a bad cover_B is refused too")
    except ValueError:
        check(True, "a bad cover_B is refused too (B is a deliverable even if not uploaded)")

    # (4) only cover_A.jpg may be the upload candidate
    try:
        A._guard(os.path.join(final, "cover_B.jpg"), os.path.join(final, "cover_B.jpg"),
                 "AbCdEfGhIjK", "dharma")
        check(False, "cover_B.jpg is refused as the upload candidate")
    except ValueError:
        check(True, "cover_B.jpg is refused as the upload candidate")

    # (5) a refused word budget aborts before thumbnails.set is reached
    before_set = called["set"]
    try:
        A.run("AbCdEfGhIjK", "dharma", ["หนึ่ง สอง สาม สี่ ห้า หก"], bg, apply=True)
        check(False, "6 words on dharma aborts the chain")
    except ValueError:
        check(called["set"] == before_set, "the abort happens before thumbnails.set")

    # (6) oversized file is refused
    big = os.path.join(tmp, "big", "cover_A.jpg")
    os.makedirs(os.path.dirname(big), exist_ok=True)
    Image.frombytes("RGB", (2560, 1440), os.urandom(2560 * 1440 * 3)).save(big, "JPEG", quality=100)
    try:
        A._guard(big, big, "AbCdEfGhIjK", "dharma")
        check(False, "a cover over 2 MB is refused")
    except ValueError:
        check(True, "a cover over 2 MB is refused")

    # (7) a malformed id is refused
    try:
        A._guard(good, good, "short", "dharma")
        check(False, "a malformed video id is refused")
    except ValueError:
        check(True, "a malformed video id is refused")

    print(f"\n{'FAILED (' + str(len(FAILS)) + ' failure(s))' if FAILS else 'PASS: 13 checks'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
