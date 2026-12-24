#!/usr/bin/env python3
"""Refuse a night build the 330-minute runner cannot finish, before it renders.

Measured 2026-12-24, the two builds that bracketed the failure:

  * 8 pieces (250 words, 11.7 min)   -> 64-78 min of job
  * 20 pieces (578 words, 26.3 min)  -> 162-167 min of job
  * 65 pieces (2,007 words, ~91 min) -> CANCELLED at the 330-min wall, unfinished

The cost tracks the PIECE count, not the minutes: every piece pays for its own card,
TTS and CRF probe (~8.6 min each), and the render of its narration is a fraction of
that. The old guard multiplied content-minutes by 3.0 and, worse, only ran when
`minutes` was passed -- the nightly path passes 0 ("use the narration's own length"),
so a 91-minute set went to the wall unchecked.

Usage: night_budget.py <content-dir>   -> exit 0 when it fits, 1 with the numbers when not.
"""
from __future__ import annotations

import glob
import os
import sys

MINUTES_PER_PIECE = 8.6     # measured 2026-12-24: (167-64)/(20-8)
WORDS_PER_MINUTE = 22.0     # 578 words -> 26.3 min; 2,007 -> ~91
CAP_MINUTES = 290           # the 330-min job minus setup, mux and upload
MAX_CONTENT_MINUTES = 90    # a Release asset caps at 1.95 GB, and 90 min is the gate's ceiling


def measure(content_dir: str) -> tuple[int, int]:
    files = sorted(glob.glob(os.path.join(content_dir, "*.txt")))
    words = 0
    for path in files:
        with open(path, encoding="utf-8") as fh:
            words += len(fh.read().split())
    return len(files), words


def verdict(pieces: int, words: int) -> str | None:
    """None when the build fits; otherwise the reason it does not."""
    minutes = words / WORDS_PER_MINUTE
    need = pieces * MINUTES_PER_PIECE
    if minutes > MAX_CONTENT_MINUTES:
        return (f"{pieces} pieces / {words} words is ~{minutes:.0f} min of narration, over the "
                f"{MAX_CONTENT_MINUTES}-min ceiling (a Release asset caps at 1.95 GB)")
    if need > CAP_MINUTES:
        return (f"{pieces} pieces needs ~{need:.0f} min of runner at the measured "
                f"{MINUTES_PER_PIECE} min/piece, over the {CAP_MINUTES}-min budget -- the last "
                f"build this size was cancelled at the 330-min wall (2026-12-24)")
    return None


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    pieces, words = measure(argv[1])
    if not pieces:
        print(f"no *.txt pieces in {argv[1]}", file=sys.stderr)
        return 2
    why = verdict(pieces, words)
    if why:
        print(f"::error::{why}", file=sys.stderr)
        return 1
    print(f"ok: {pieces} pieces / {words} words (~{words / WORDS_PER_MINUTE:.0f} min, "
          f"~{pieces * MINUTES_PER_PIECE:.0f} min of runner) fits the 330-min job")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
