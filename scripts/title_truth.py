#!/usr/bin/env python3
"""A title that names a length must name the file's real length.

Measured 2026-12-16: the ledgers carry titles like "ธรรมะก่อนนอน 90 นาที" while the
file is a 10-16 minute narration repeated to 93 minutes, and after the repeat was
removed (commit d2df954) the same titles would promise 90 minutes on a 12 minute
file. A false claim in the title is a policy problem on its own (misleading
metadata) and it is what the viewer sees first.

`align()` rewrites the first "<n> นาที" to the real, floored minute count. Floor,
never round: a 17.4 minute file may say 17, never 18.
"""
from __future__ import annotations

import re

CLAIM = re.compile(r"(\d{1,3})\s*นาที")


def minutes_from_hms(hms: str | None) -> int | None:
    """'01:32:58' or '32:58' -> whole minutes, or None if unreadable."""
    if not hms:
        return None
    parts = str(hms).strip().split(":")
    if not all(p.strip().isdigit() for p in parts) or not 1 <= len(parts) <= 3:
        return None
    seconds = 0
    for p in parts:
        seconds = seconds * 60 + int(p)
    return seconds // 60


def align(title: str, minutes: int | None) -> str:
    """Replace the first length claim with the real length; leave the rest alone."""
    if not title or minutes is None or minutes < 1:
        return title
    m = CLAIM.search(title)
    if not m:
        return title
    if int(m.group(1)) == minutes:
        return title
    return title[:m.start()] + f"{minutes} นาที" + title[m.end():]


def main() -> int:
    import sys

    if len(sys.argv) != 3:
        print("usage: title_truth.py '<title>' HH:MM:SS")
        return 2
    print(align(sys.argv[1], minutes_from_hms(sys.argv[2])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
