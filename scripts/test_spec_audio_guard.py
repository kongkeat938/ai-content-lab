#!/usr/bin/env python3
"""The 2026-12-29 cost: four builds for one episode because the text changed and the voices did not.

Each case plants one of the three numbers `qa_gate` judges and requires the guard to refuse it --
and one case requires the guard NOT to refuse on a stale timestamp, because the first version did
exactly that to an episode that had already passed.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_spec_audio_guard as G  # noqa: E402


def cases() -> int:
    bad = 0

    ok, why = G.check(3, [18.0, 300.0, 300.0])
    print(("ok   " if ok else "FAIL ") + "a complete narration passes")
    bad += 0 if ok else 1

    ok, why = G.check(13, [13.0] * 13)
    good = (not ok) and any("under the 600s floor" in r for r in why)
    print(("ok   " if good else "FAIL ") + f"the 5.2-minute episode is refused: {why[:1]}")
    bad += 0 if good else 1

    ok, why = G.check(14, [20.0] * 13)
    good = (not ok) and any("covers 13 of 14" in r for r in why)
    print(("ok   " if good else "FAIL ") + "a missing vNN.mp3 is refused")
    bad += 0 if good else 1

    ok, why = G.check(2, [48.3, 400.0])
    good = (not ok) and any("hook (section 1) is 48.3s" in r for r in why)
    print(("ok   " if good else "FAIL ") + "the 48-second hook is refused")
    bad += 0 if good else 1

    ok, why = G.check(2, [1.2, 700.0])
    good = (not ok) and any("outside 2-30s" in r for r in why)
    print(("ok   " if good else "FAIL ") + "a sub-2s hook is refused")
    bad += 0 if good else 1

    ok, why = G.check(15, [17.4] + [61.0] * 14)
    print(("ok   " if ok else "FAIL ") + f"the measured grade-A shape passes: {why}")
    bad += 0 if ok else 1

    d = tempfile.mkdtemp()
    spec = os.path.join(d, "spec.json")
    audio = os.path.join(d, "audio")
    os.makedirs(audio)
    open(spec, "w").write(json.dumps({"sections": [{"text": "a", "images": ["x"]}]}))
    v = os.path.join(audio, "v00.mp3")
    open(v, "wb").write(b"\0" * 8)
    os.utime(v, (1, 1))
    os.utime(spec, (2, 2))
    real = G.duration_of
    G.duration_of = lambda path: 15.0
    try:
        rc = G.main(["--spec", spec, "--audio-dir", audio, "--min-sec", "10"])
    finally:
        G.duration_of = real
    good = rc == 0
    print(("ok   " if good else "FAIL ") + "a stale timestamp is a warning, not a refusal")
    bad += 0 if good else 1

    return bad


if __name__ == "__main__":
    sys.exit(1 if cases() else 0)
