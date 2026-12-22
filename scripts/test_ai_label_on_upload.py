#!/usr/bin/env python3
"""Every path that writes a video's status must carry the synthetic-media disclosure.

K's standing directive (2026-12-20): every upload is disclosed as altered/synthetic.
The flag is write-only -- `videos.list` never returns it -- so the only way to keep
the promise is to send it on every insert and every update. `videos.update` REPLACES
the whole `status` (measured: `topics/05`), so a tool that re-publishes a clip without
the flag silently removes the disclosure from a video that had it.

    python3 scripts/test_ai_label_on_upload.py
"""
from __future__ import annotations

import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FLAG = "containsSyntheticMedia"
WINDOW_BEFORE, WINDOW_AFTER = 250, 700
# These write a *playlist* status, which has no synthetic-media field at all.
PLAYLIST_WRITERS = {"af_playlist.py", "channel_overhaul.py"}
KEY = re.compile(r'"privacyStatus"\s*:')


def bodies(src: str):
    """Every status body that names privacyStatus, as a window around the key."""
    for m in KEY.finditer(src):
        i = m.start()
        yield src[max(0, i - WINDOW_BEFORE):i + WINDOW_AFTER]


def main() -> int:
    offenders, checked = [], []
    for path in sorted(glob.glob(os.path.join(HERE, "*.py"))):
        name = os.path.basename(path)
        if name.startswith("test_") or name in PLAYLIST_WRITERS:
            continue
        src = open(path, encoding="utf-8").read()
        found = list(bodies(src))
        if not found:
            continue
        checked.append(f"{name} ({len(found)})")
        for n, body in enumerate(found, 1):
            if FLAG not in body:
                offenders.append(f"{name}: status body #{n} has no {FLAG}")
    for item in checked:
        print(f"ok   scanned {item}")
    for item in offenders:
        print(f"FAIL {item}")
    if not checked:
        print("FAIL no upload path was found to scan -- the sweep is blind")
        return 1
    print(("PASS: " if not offenders else "FAILED: ")
          + f"{len(offenders)} status body without the disclosure")
    return 0 if not offenders else 1


if __name__ == "__main__":
    sys.exit(main())
