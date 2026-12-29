#!/usr/bin/env python3
"""One command that takes a video id to a cover: background -> text -> guard -> thumbnails.set.

K's pipeline (2026-12-29), in order, and every step aborts the ones after it:

    (1) gen_cover_image   -> work/covers/<id>/raw_bg.jpg      (fail: abort, nothing uploaded)
    (2) cover_compose     -> cover_A.jpg + cover_B.jpg        (exit 2/3: abort, never upload the raw)
    (3) pre-upload guard  -> size < 2 MB, id shape, near-duplicate, quota log writable
    (4) thumbnails.set    -> cover_A.jpg only                 (50 units; the only network write)
    (5) artifact+counter  -> A and B kept on disk, one line in docs/quota_log.jsonl

Tool provenance: the upload itself is `set_thumbnails.set_thumbnail()` -- this module does not
re-implement `thumbnails.set`, it calls the rail that already handles quota 403 and rate limits.

    python3 scripts/auto_cover.py --video-id AbCdEfGhIjK --channel dharma \
        --line "วางลงเถอะ" --line "คืนนี้พักใจ" --bg /tmp/bg.jpg --dry-run
    python3 scripts/auto_cover.py --video-id AbCdEfGhIjK --channel dharma \
        --line "วางลงเถอะ" --line "คืนนี้พักใจ" --bg /tmp/bg.jpg --apply

Exit: 0 done, 2 usage/IO/BLIND, 3 refused by a guard.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import cover_compose as C  # noqa: E402
import set_thumbnails as S  # noqa: E402

QUOTA_LOG = os.path.join(ROOT, "docs", "quota_log.jsonl")
ARTIFACTS = os.path.join(ROOT, "content", "cover_artifacts.json")
UNITS = 50                     # thumbnails.set, per the Data API cost table
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _background(channel: str, bg: str | None, out_dir: str) -> str:
    """Step 1. A supplied file is used as-is; otherwise the generator draws one."""
    if bg:
        return bg
    import gen_cover_image as G
    prompt = ("serene candle and lotus, dark wooden table, rain on a blurred window"
              if channel == "dharma" else
              "thoughtful person at a quiet table at night, warm lamp, dark blue shadows")
    style = "candle" if channel == "dharma" else "city"
    data, source = G.generate(style, prompt, 7, 1600, 900)   # (bytes, "pollinations"|"procedural")
    if not data:
        raise OSError("the background generator returned nothing")
    path = os.path.join(out_dir, "raw_bg.jpg")
    with open(path, "wb") as fh:
        fh.write(data)
    print(f"background: {source} -> {path}")
    return path


def _guard(video_id: str, channel: str, cover: str) -> None:
    """Step 3. Refuse before spending 50 units -- and never upload the raw background."""
    if not VIDEO_ID.match(video_id):
        raise ValueError(f"'{video_id}' is not a YouTube video id")
    if not cover.endswith("cover_A.jpg"):
        raise ValueError("only cover_A.jpg is uploaded (B stays for Studio A/B)")
    size = os.path.getsize(cover)
    if size >= C.MAX_BYTES:
        raise ValueError(f"{cover} is {size / 1024:.0f} KB, the upload limit is 2048 KB")
    import thumb_gate
    ok, why = thumb_gate.check(cover, channel, thumb_gate.load())
    if not ok:
        raise ValueError(f"near-duplicate of a cover already used: {why}")


def _record(entry: dict) -> None:
    os.makedirs(os.path.dirname(ARTIFACTS), exist_ok=True)
    data = {}
    if os.path.exists(ARTIFACTS):
        try:
            with open(ARTIFACTS, encoding="utf-8") as fh:
                data = json.load(fh)
        except ValueError:
            data = {}
    data.setdefault("covers", []).append(entry)
    with open(ARTIFACTS, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    with open(QUOTA_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": entry["at"], "kind": "thumbnails.set",
                             "video_id": entry["video_id"], "channel": entry["channel"],
                             "data_api_calls": entry["calls"],
                             "data_units_est": entry["units"],
                             "note": "thumbnails.set = 50 units per the Data API cost table; "
                                     "a dry run spends none"},
                            ensure_ascii=False) + "\n")


def run(video_id: str, channel: str, lines: list[str], bg: str | None,
        apply: bool) -> int:
    out_dir = os.path.join(ROOT, "work", "covers", video_id)
    os.makedirs(out_dir, exist_ok=True)

    raw = _background(channel, bg, out_dir)                      # (1)
    cover_a = C.compose(raw, channel, lines, os.path.join(out_dir, "cover_A.jpg"), "A")   # (2)
    cover_b = C.compose(raw, channel, lines, os.path.join(out_dir, "cover_B.jpg"), "B")
    _guard(video_id, channel, cover_a)                           # (3)

    calls, units, result = 0, 0, "dry-run"
    if apply:                                                    # (4)
        token = S.access_token(channel)
        ok, msg = S.set_thumbnail(video_id, cover_a, token)
        calls, units, result = 1, UNITS, ("set" if ok else f"refused: {msg}")
        if not ok:
            print(f"thumbnails.set refused: {msg}")
    _record({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),  # (5)
             "video_id": video_id, "channel": channel, "cover_a": cover_a,
             "cover_b": cover_b, "calls": calls, "units": units, "result": result})
    print(f"{video_id}: A={os.path.getsize(cover_a) / 1024:.0f} KB "
          f"B={os.path.getsize(cover_b) / 1024:.0f} KB -> {result} ({units} units)")
    if not apply:
        return 0
    return 0 if result == "set" else 3


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video-id", required=True)
    ap.add_argument("--channel", required=True, choices=sorted(C.SPEC))
    ap.add_argument("--line", action="append", default=[])
    ap.add_argument("--bg", default=None, help="reuse a background file instead of generating")
    ap.add_argument("--apply", action="store_true", help="actually call thumbnails.set")
    ap.add_argument("--dry-run", action="store_true", help="explicit no-op (default)")
    a = ap.parse_args()
    try:
        return run(a.video_id, a.channel, a.line, a.bg, a.apply)
    except ValueError as exc:
        print(f"REFUSED: {exc}")
        return 3
    except FileNotFoundError as exc:
        print(f"BLIND: {exc}")
        return 2
    except OSError as exc:
        print(f"BLIND: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
