#!/usr/bin/env python3
"""A rebuild that is a different file must not inherit the old video's identity.

Measured 2026-12-02: the 90-minute dharma build was written into the key
night_dharma_01, which has been live since 2026-11-08 as a 30-minute file. The key
kept its video_id, so publish-batch printed "already live QbVcMb8-DlI -- skipping",
the 824 MB / 98.9-minute file was never uploaded, and the manifest described a video
that does not exist. Nothing went red.

Two rules, both checked here:
  * queue_entry() gives a materially different rebuild its own key;
  * duration_mismatches() reports any entry whose live video is not the one it says.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import add_release_to_manifest as AR  # noqa: E402
import publish_batch as PB  # noqa: E402


def main() -> int:
    bad: list[str] = []
    live = {"key": "night_dharma_01", "state": "published", "video_id": "QbVcMb8-DlI",
            "duration_sec": 1823.0, "title": "old title"}
    vids = [live]

    longer = {"key": "night_dharma_01", "state": "ready", "duration_sec": 5934.9,
              "title": "new title"}
    action = AR.queue_entry(vids, longer, receipt={"ok": True})
    if action != "added":
        bad.append(f"a different-length rebuild was {action!r}, not added")
    if longer.get("video_id"):
        bad.append("the rebuild inherited the live video_id -- it would never upload")
    if longer.get("key") == "night_dharma_01":
        bad.append("the rebuild kept the live key -- the uploader would skip it")
    if live.get("duration_sec") != 1823.0 or live.get("state") != "published":
        bad.append("the live entry was modified")

    rerender = {"key": "night_auto_202646", "state": "ready", "duration_sec": 1000.0,
                "title": "t"}
    vids2 = [{"key": "night_auto_202646", "state": "published", "video_id": "AAA",
              "duration_sec": 1000.0}]
    action2 = AR.queue_entry(vids2, rerender, receipt={"ok": True})
    if action2 != "updated" or rerender.get("video_id") != "AAA":
        bad.append("a same-length re-render must keep its video_id (no re-upload)")

    # d and e are the overshoot case measured 2026-12-05: the manifest records the length the
    # entry ASKED for, the builder produced more (90 -> 126 min, 20 -> 39.7 min), and the old
    # symmetric tolerance called every one of those a lie about a file that had just uploaded.
    man = {"videos": [{"key": "a", "video_id": "X", "duration_sec": 5934.9},
                      {"key": "b", "video_id": "Y", "duration_sec": 1832.6},
                      {"key": "c", "video_id": "Z", "duration_sec": 600.0},
                      {"key": "d", "video_id": "W", "duration_sec": 5400.0},
                      {"key": "e", "video_id": "V", "duration_sec": 1200.0}]}
    check = getattr(PB, "duration_mismatches", None)
    if check is None:
        bad.append("publish_batch has no duration_mismatches -- a stale video_id "
                   "cannot be detected")
        found = []
    else:
        found = check(man, {"X": 1823.0, "Y": 1832.0, "Z": 601.0,
                            "W": 7560.0, "V": 2382.0})
    if [f[0] for f in found] != ["a"]:
        bad.append(f"duration_mismatches found {found}, expected only 'a'")

    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print("OK: a different rebuild gets its own key; a re-render keeps its id; "
          "a mismatched video_id is reported")
    return 0


if __name__ == "__main__":
    sys.exit(main())
