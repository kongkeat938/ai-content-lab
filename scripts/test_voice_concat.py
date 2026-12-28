#!/usr/bin/env python3
"""The narration track must not lose its high band on the way into the mix.

Measured 2026-12-27 on the real rail: build 52091438797 rendered a fifteen-minute episode and was
held with "audio stops at 7 kHz (long-term spectrum) -- that is telephone-band". The source was not
the problem -- gTTS hands back an 11 kHz narration -- and neither was the music bed: mixing a bed
16 dB down does not move the measurement at all. The culprit was this repo's own join step, which
wrote `-c:a libmp3lame` with no bitrate: 32 kbps at 24 kHz, which cut 11 kHz down to 8 kHz.

So the guard is a tone test. A 10 kHz tone survives a correct join and is destroyed by the old one.
Both directions run here: the fixed function must keep the tone, and the old command must lose it,
because a guard that cannot fail proves nothing.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import af_longform_build  # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


def tone(path: str) -> None:
    """Three seconds of a 10 kHz tone at 24 kHz mono -- the shape gTTS returns."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=10000:sample_rate=24000:duration=3",
                    "-ac", "1", "-c:a", "libmp3lame", "-b:a", "96k", path], check=True,
                   stdin=subprocess.DEVNULL)


def high_band_db(path: str) -> float:
    """Mean level above 9 kHz. The tone lives here; a lowpass encode leaves only noise."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af",
                          "highpass=f=9000:poles=2,volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True,
                         stdin=subprocess.DEVNULL).stderr
    m = re.search(r"mean_volume: (-?[\d.]+) dB", out)
    return float(m.group(1)) if m else float("nan")


tmp = tempfile.mkdtemp(prefix="af_voice_")
try:
    a, b = os.path.join(tmp, "a.mp3"), os.path.join(tmp, "b.mp3")
    tone(a)
    tone(b)
    source = high_band_db(a)
    check(source > -40, f"the fixture tone is above 9 kHz ({source} dB)")

    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as fh:
        fh.write(f"file '{a}'\nfile '{b}'\n")

    kept = af_longform_build.concat_voice(lst, tmp)
    kept_db = high_band_db(kept)
    check(kept.endswith(".wav"), f"the join writes a lossless file ({os.path.basename(kept)})")
    check(kept_db > source - 6,
          f"the joined narration keeps the high band ({kept_db} dB against {source} dB)")

    old = os.path.join(tmp, "old.mp3")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c:a", "libmp3lame", old], check=True,
                   stdin=subprocess.DEVNULL)
    old_db = high_band_db(old)
    check(old_db < source - 20,
          f"the old 32 kbps join loses it, so this test can fail ({old_db} dB)")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"FAILED ({len(failures)} failures)")
    for f in failures:
        print("  -", f)
    raise SystemExit(1)
print("PASS: the narration join keeps the full spectrum, and the old encode is caught")
