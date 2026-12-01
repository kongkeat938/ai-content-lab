#!/usr/bin/env python3
"""Last-resort Thai narration, so the long-form rail can still build.

Measured 2026-12-01: edge-tts failed at synthesis on three consecutive GitHub runs
(five attempts each) while the same call succeeded from a different network -- the
service is refusing runner IPs. The cloned voice (scripts/tts_fish.py) is the
preferred fallback, but it needs FISH_API_KEY and this repository has none.

So: gTTS, Google Translate's own read-aloud endpoint. It is free and keyless, and it
is used only when both edge-tts and the cloned voice are unavailable. The voice is a
flat read -- fine for a knowledge compilation, wrong for the channels that trade on
K's voice -- which is why it sits last in the chain and never replaces the others.

    python3 scripts/tts_gtts.py --text "สวัสดีครับ" --out /tmp/a.mp3
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile

MAX_CHARS = 180  # the endpoint truncates long input; chunk on sentence boundaries


def available() -> bool:
    try:
        import gtts  # noqa: F401
    except ImportError:
        return False
    return True


def _chunks(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?ฯ])\s+|\n+", text) if p.strip()]
    out: list[str] = []
    for p in parts:
        while len(p) > MAX_CHARS:
            out.append(p[:MAX_CHARS])
            p = p[MAX_CHARS:]
        if p:
            out.append(p)
    return out or [text[:MAX_CHARS]]


def synth(text: str, out: str, lang: str = "th") -> str:
    from gtts import gTTS

    pieces = _chunks(text)
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for i, piece in enumerate(pieces):
            path = os.path.join(tmp, f"{i:04d}.mp3")
            gTTS(piece, lang=lang).save(path)
            files.append(path)
        if len(files) == 1:
            os.replace(files[0], out)
            return out
        listing = os.path.join(tmp, "list.txt")
        with open(listing, "w", encoding="utf-8") as fh:
            for f in files:
                fh.write(f"file '{f}'\n")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat",
                        "-safe", "0", "-i", listing, "-c", "copy", out], check=True,
                       stdin=subprocess.DEVNULL)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text")
    ap.add_argument("--script", help="file holding the narration text")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    text = a.text or (open(a.script, encoding="utf-8").read() if a.script else "")
    if not text.strip():
        print("nothing to say", file=sys.stderr)
        return 2
    if not available():
        print("gtts is not installed", file=sys.stderr)
        return 2
    synth(text, a.out)
    print(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
