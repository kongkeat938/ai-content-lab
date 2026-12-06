"""A Short never links to a long-form that is not live.

Measured 2026-12-05: Short 211 went public at 18:36 and its first line pointed at
the 90-minute video scheduled for the next evening, so every viewer who tapped
"more" hit a private video. The newest long-form is uploaded private and
scheduled, so the funnel now checks privacy and steps back to the newest one that
is actually public.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import publish_shorts as ps  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "publish.json")
        json.dump({"videos": [
            {"key": "old", "state": "published", "video_id": "AAA", "duration_sec": 7200},
            {"key": "mid", "state": "published", "video_id": "BBB", "duration_sec": 5693.2},
            {"key": "new", "state": "published", "video_id": "CCC", "duration_sec": 5694.0},
            {"key": "gone", "state": "abandoned", "video_id": "", "duration_sec": 0},
        ]}, open(path, "w"))
        spec = {"longform_manifest": path, "tail": "ดูเต็ม {minutes} นาที → {long}", "token": "X"}

        got = ps.longform_target(spec, privacy={"AAA": "public", "BBB": "public", "CCC": "private"})
        check(got == ("https://youtu.be/BBB", 90),
              f"a scheduled-private newest is skipped, the 95-min one is linked ({got})")

        got = ps.longform_target(spec, privacy={"AAA": "public", "BBB": "unlisted", "CCC": "private"})
        check(got == ("https://youtu.be/AAA", 120), f"unlisted is skipped too ({got})")

        got = ps.longform_target(spec, privacy={"AAA": "private", "BBB": "private", "CCC": "private"})
        check(got is None, "with nothing public there is no target")

        tail = ps.tail_text(spec, privacy={"AAA": "public", "BBB": "public", "CCC": "private"})
        check("BBB" in tail and "90 นาที" in tail,
              f"the tail carries the live link and its real length ({tail})")
        check("120" not in tail, "the old hard-coded 120 minutes is gone")

        tail = ps.tail_text(spec, privacy={"AAA": "private", "BBB": "private", "CCC": "private"})
        check(ps.LONG_URL in tail, f"with nothing public the fixed fallback is used ({tail})")

        # An answer the API does not know (a deleted video) is not linked.
        got = ps.longform_target(spec, privacy={"AAA": "public", "BBB": "public"})
        check(got == ("https://youtu.be/BBB", 90), f"an unknown newest is skipped ({got})")

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)} failure(s))")
        return 1
    print("PASS: the funnel only links a long-form that is live")
    return 0


if __name__ == "__main__":
    sys.exit(main())
