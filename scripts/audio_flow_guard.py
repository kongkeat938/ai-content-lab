#!/usr/bin/env python3
"""Is there anything to listen to? A bedtime track whose air is half silence will not hold.

edge-tts pauses ~1.1 s per newline in the script, so a piece written one clause per line
becomes a metronome: a second of speech, a second of dead air, for ninety minutes. Measured
2026-12-28 on `content/night_auto_*`: a 25-line piece held only **66% speech** with a
one-second hole every two seconds, and the channel's own retention curve drops 61-83 points
between minute one and minute two on every long-form -- the listener leaves exactly when the
holes start to sound like the end of the file.

The measure is the duty cycle: speech seconds / total seconds, from ffmpeg's silencedetect.
Two things are refused, and both can fail:

  * speech ratio below `SPEECH_MIN` -- the file is mostly pauses
  * a single silent hole longer than `GAP_MAX` inside the opening `OPENING_SEC` -- the part
    a viewer is still deciding in

    python3 scripts/audio_flow_guard.py work/night/voice.wav
    python3 scripts/audio_flow_guard.py --json work/night/voice.wav
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

SPEECH_MIN = 0.78
GAP_MAX = 2.0          # seconds, inside the opening
OPENING_SEC = 300.0
GAP_MAX_ANY = 6.0      # the tail may breathe; a mid-file hole may not
NOISE_DB = -45


def ffmpeg_bin() -> str:
    """ffmpeg from PATH, else the static wheel -- `scripts/progress.py` shadows `progress`,
    so the wheel is imported only after this file's own directory leaves sys.path."""
    from shutil import which
    found = which("ffmpeg")
    if found:
        return found
    saved, here = list(sys.path), os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [x for x in sys.path if x not in ("", here)]
    try:
        import static_ffmpeg
        static_ffmpeg.add_paths()
    finally:
        sys.path[:] = saved
    return which("ffmpeg") or "ffmpeg"


def probe_bin() -> str:
    """ffprobe beside the ffmpeg that `ffmpeg_bin()` resolved, else from PATH."""
    from shutil import which
    ff = ffmpeg_bin()
    beside = os.path.join(os.path.dirname(ff), "ffprobe")
    return beside if os.path.exists(beside) else (which("ffprobe") or "ffprobe")


def measure(path: str) -> dict:
    tmp = path + ".flow.wav"
    run = [ffmpeg_bin(), "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", "16000", tmp]
    subprocess.run(run, check=True, capture_output=True)
    try:
        proc = subprocess.run(
            [ffmpeg_bin(), "-hide_banner", "-nostats", "-i", tmp, "-af",
             f"silencedetect=noise={NOISE_DB}dB:d=0.30", "-f", "null", "-"],
            capture_output=True, text=True)
        log = proc.stderr
        dur = float(subprocess.run(
            [probe_bin(), "-v", "error", "-show_entries",
             "format=duration", "-of", "csv=p=0", tmp],
            capture_output=True, text=True).stdout.strip() or 0)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

    gaps = []
    start = None
    for line in log.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            start = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            gaps.append((start, float(m.group(1))))
            start = None
    silence = sum(b - a for a, b in gaps)
    return {"duration": round(dur, 2), "silence": round(silence, 2),
            "speech_ratio": round((dur - silence) / dur, 3) if dur else 0.0,
            "gaps": [(round(a, 2), round(b, 2)) for a, b in gaps]}


def check(m: dict) -> list[str]:
    """Every reason the file is refused, so one build run says all of it."""
    why = []
    if m["speech_ratio"] < SPEECH_MIN:
        why.append(f"only {m['speech_ratio'] * 100:.0f}% of the file is speech "
                   f"(floor {SPEECH_MIN * 100:.0f}%) -- the air, not the voice, is the track")
    for a, b in m["gaps"]:
        if a < OPENING_SEC and (b - a) > GAP_MAX:
            why.append(f"{b - a:.1f}s of silence at {a:.0f}s -- inside the opening, where a "
                       f"hole reads as the end of the file (max {GAP_MAX}s)")
        elif (b - a) > GAP_MAX_ANY:
            why.append(f"{b - a:.1f}s of silence at {a:.0f}s (max {GAP_MAX_ANY}s)")
    return why


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("audio")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not os.path.exists(a.audio):
        print(f"BLIND: no file at {a.audio}", file=sys.stderr)
        return 2
    m = measure(a.audio)
    why = check(m)
    if a.json:
        print(json.dumps({**m, "reasons": why}, ensure_ascii=False))
    else:
        print(f"{a.audio}: {m['duration']:.0f}s, speech {m['speech_ratio'] * 100:.0f}%, "
              f"{len(m['gaps'])} gap(s)")
        for w in why:
            print(f"  REFUSE {w}")
    return 1 if why else 0


if __name__ == "__main__":
    raise SystemExit(main())
