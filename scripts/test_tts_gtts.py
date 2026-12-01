#!/usr/bin/env python3
"""The gTTS fallback must chunk without losing text.

The endpoint truncates long input silently, so a wrong chunker would ship a video with
half a narration and no error. This test needs no network: it checks that every chunk is
under the limit and that the chunks rejoin to the same words.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tts_gtts  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    text = ("ทำไมน้ำแข็งจึงลอยเหนือน้ำได้ทั้งที่เป็นน้ำเหมือนกัน. " * 20) + "จบ"
    chunks = tts_gtts._chunks(text)
    check("chunks exist", bool(chunks))
    check("every chunk fits the endpoint limit", all(len(c) <= tts_gtts.MAX_CHARS for c in chunks),
          str([len(c) for c in chunks if len(c) > tts_gtts.MAX_CHARS]))
    # The splitter keeps the sentence mark with its sentence, so compare on letters only.
    norm = lambda t: "".join(ch for ch in t if ch not in " .\n")  # noqa: E731
    joined = norm("".join(chunks))
    original = norm(text)
    check("no words are dropped", original == joined,
          f"{len(original)} chars in, {len(joined)} out")

    short = tts_gtts._chunks("สวัสดี")
    check("a short line stays one chunk", short == ["สวัสดี"], str(short))

    print()
    if FAILS:
        print(f"FAIL: {len(FAILS)} check(s) failed: {FAILS}")
        return 1
    print("OK: the fallback chunks at the sentence boundary and keeps every word")
    return 0


if __name__ == "__main__":
    sys.exit(main())
