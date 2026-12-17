#!/usr/bin/env python3
"""A long-form build must never repeat the narration to reach its target.

Measured 2026-12-16: every release carried `cycles` 5-9 in its receipt -- a 93
minute video was a 10-16 minute narration repeated, with the piece order rotated
so the loop was hard to hear. Average view duration never reached one cycle
(AVD 88-774 s against cycles of 620-1978 s), so the repeats bought no watch
time while costing 7.7x the render, and YouTube's monetization policy bars
content that "looks like it's made with a template" and asks that "the
substance of each video be materially varied".

The bed now carries the extra length. This guard fails if repetition or a
truncating mix comes back.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_compilation  # noqa: E402

SOURCE = Path(make_compilation.__file__).resolve()


def main() -> int:
    failures = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok else '  ' + detail}")
        if not ok:
            failures.append(name)

    parts = ["a.mp3", "b.mp3", "c.mp3"]
    for target in (0, 45, 600, 5400, 7200):
        seq, cycles = make_compilation.sequence_to_length(parts, target)
        check(f"cycles == 1 for a {target}s target", cycles == 1, f"cycles={cycles}")
        check(f"pieces unchanged for a {target}s target", seq == parts, f"{seq}")

    check("bed covers a longer target",
          make_compilation.plan_lengths(640.0, 5400.0) == 5400.0,
          f"{make_compilation.plan_lengths(640.0, 5400.0)}")
    check("bed is never shorter than the narration",
          make_compilation.plan_lengths(640.0, 0.0) == 640.0,
          f"{make_compilation.plan_lengths(640.0, 0.0)}")

    source = SOURCE.read_text(encoding="utf-8")
    check("mix does not truncate to the voice length",
          "duration=first" not in source,
          "duration=first cuts the bed off at the end of the narration")
    check("mix runs to the longest input",
          "duration=longest" in source,
          "the bed must keep playing after the narration ends")

    # The picture must cover the audio, or the `-shortest` mux cuts the file back
    # to the narration (measured 2026-12-17: a 90-minute build came out 609 s and
    # failed the loudness gate at -11.0 LUFS).
    import make_chapter_video  # noqa: E402

    info = {"pieces": [{"name": f"p{i}", "duration_sec": 60.0} for i in range(6)],
            "cycles": 1}
    segs = make_chapter_video.coalesce(make_chapter_video.piece_boundaries(info), 60)
    filled = make_chapter_video.fill_to_audio(segs, 5400.0)
    check("a 90 min audio is covered by the picture timeline",
          abs(sum(d for _, d in filled) - 5400.0) < 0.1,
          f"{sum(d for _, d in filled)}s")
    old = {"pieces": [{"name": f"p{i}", "duration_sec": 60.0} for i in range(6)],
           "cycles": 9}
    osegs = make_chapter_video.coalesce(make_chapter_video.piece_boundaries(old), 60)
    kept = make_chapter_video.fill_to_audio(osegs, 3200.0)
    check("a timeline longer than the audio is left alone",
          abs(sum(d for _, d in kept) - sum(d for _, d in osegs)) < 0.1,
          f"{sum(d for _, d in kept)}s")
    check("the chapter renderer fills the picture to the audio length",
          "segs = fill_to_audio(" in Path(make_chapter_video.__file__).read_text(encoding="utf-8"),
          "make_chapter_video must call fill_to_audio in build()")
    longest = max(d for _, d in filled)
    check("no single card holds the screen past the 3-minute floor",
          longest <= make_chapter_video.MAX_CARD_SEC + 0.1,
          f"{longest:.0f}s on one card")
    check("the filled timeline stays inside the card cap",
          len(filled) <= make_chapter_video.MAX_CARDS,
          f"{len(filled)} cards")

    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed -- narration must play once")
        return 1
    print("\nOK: narration plays once; the bed carries the length")
    return 0


if __name__ == "__main__":
    sys.exit(main())
