#!/usr/bin/env python3
"""The duty-cycle guard must be able to refuse -- checked on real audio, not on a mock.

Two files are generated with ffmpeg: one that alternates a second of speech with a second of
silence (the shape measured on the night compilations, 66% speech), and one that holds a long
phrase with a short breath. The guard must refuse the first and pass the second; a guard that
passes both proves nothing.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import audio_flow_guard as FLOW  # noqa: E402
import make_compilation as MC  # noqa: E402

FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not ok:
        FAILS.append(name)


def burst(path: str, speech: float, gap: float, reps: int) -> None:
    ffmpeg = FLOW.ffmpeg_bin()
    parts = []
    for _ in range(reps):
        parts.append(f"sine=frequency=220:duration={speech}")
        parts.append(f"anullsrc=r=44100:cl=mono:d={gap}")
    inputs = []
    for i, p in enumerate(parts):
        inputs += ["-f", "lavfi", "-t", str(speech if i % 2 == 0 else gap), "-i", p]
    filt = "".join(f"[{i}:a]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[a]"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", *inputs,
                    "-filter_complex", filt, "-map", "[a]", path], check=True)


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="flow_guard_")
    choppy = os.path.join(tmp, "choppy.wav")
    flowing = os.path.join(tmp, "flowing.wav")
    burst(choppy, 1.0, 1.0, 12)
    burst(flowing, 8.0, 0.4, 6)

    m = FLOW.measure(choppy)
    check("refuses a metronome file", bool(FLOW.check(m)),
          f"speech {m['speech_ratio'] * 100:.0f}%, {len(m['gaps'])} gaps")
    m2 = FLOW.measure(flowing)
    check("passes a flowing file", not FLOW.check(m2),
          f"speech {m2['speech_ratio'] * 100:.0f}%")

    text = "เสียงถอนหายใจในห้องมืด\nกับตัวเลขในบัญชีที่วิ่งวนในหัว\nเงินก้อนโตที่ยังต้องหา\n" * 6
    flowed = MC.flow_lines(text)
    check("merges clause-per-line text", len(flowed.strip().splitlines()) < len(text.strip().splitlines()),
          f"{len(text.strip().splitlines())} -> {len(flowed.strip().splitlines())} lines")
    check("keeps every word", set(text.split()) == set(flowed.split()))
    shortish = "a\nb\nc\n"
    check("leaves a one-sentence script alone", MC.flow_lines(shortish).strip() == "a b c")

    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
