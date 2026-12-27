#!/usr/bin/env python3
"""A mains hum in the music bed must not reach the master.

Measured 2026-12-27: `ch1_auto_202651_g163` was refused by the reviewer --
"mains hum 13.5 dB at 49.6 Hz, above its neighbours (50/60 Hz line)". The voice
chain already high-passes at 85 Hz, so the bed is the only route a 49.6 Hz tone
has. `mix()` now high-passes the bed at 80 Hz; this measures the result.

A guard must be able to FAIL: `--selftest` mixes with the filter disabled and
expects the tone to survive.
"""
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_compilation as MC  # noqa: E402

HUM = 49.6
VOICE = 200.0


def tone(path: str, freqs: dict, seconds: float = 3.0) -> None:
    parts, labels = [], []
    for i, (f, a) in enumerate(freqs.items()):
        parts.append(f"sine=frequency={f}:duration={seconds}:sample_rate=48000")
        labels.append(f"[{i}:a]volume={a}[s{i}]")
    fc = ";".join(labels) + ";" + "".join(f"[s{i}]" for i in range(len(freqs)))
    fc += f"amix=inputs={len(freqs)}:normalize=0[out]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *sum(
        (["-f", "lavfi", "-i", p] for p in parts), []),
        "-filter_complex", fc, "-map", "[out]", "-ac", "2", path], check=True,
        stdin=subprocess.DEVNULL)


def level_db(path: str, freq: float) -> float:
    with wave.open(path) as w:
        rate, n = w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    x = np.frombuffer(raw, dtype=np.int16).astype(float).reshape(-1, 2)[:, 0]
    x = x / 32768.0
    win = x[: int(rate * 2.0)]
    spec = np.abs(np.fft.rfft(win * np.hanning(len(win))))
    bin_hz = rate / len(win)
    lo = max(0, int((freq - 3) / bin_hz))
    hi = int((freq + 3) / bin_hz) + 1
    peak = spec[lo:hi].max() if hi > lo else 1e-12
    return 20 * np.log10(max(peak, 1e-12))


def main() -> int:
    selftest = "--selftest" in sys.argv
    tmp = tempfile.mkdtemp(prefix="hum_")
    voice, bed, out = (os.path.join(tmp, n) for n in ("v.wav", "b.wav", "mix.wav"))
    tone(voice, {VOICE: 0.25})
    tone(bed, {HUM: 0.35})
    before = level_db(bed, HUM)
    if selftest:
        MC.BED_HIGHPASS = 0      # the pre-fix mix: no filter on the bed
    MC.mix(voice, bed, out)
    filtered = level_db(out, HUM)
    keep, MC.BED_HIGHPASS = MC.BED_HIGHPASS, 0
    MC.mix(voice, bed, out + ".flat.wav")
    unfiltered = level_db(out + ".flat.wav", HUM)
    MC.BED_HIGHPASS = keep
    cut = unfiltered - filtered
    print(f"49.6 Hz in the mix: {unfiltered:.1f} dBFS unfiltered -> "
          f"{filtered:.1f} dBFS with the bed high-pass ({cut:.1f} dB cut; "
          f"bed alone {before:.1f})")
    drop = before - filtered
    # The bed is attenuated ~15 dB to sit under the voice, so an unfiltered hum
    # still drops ~15 dB in the mix -- the filter's own contribution is the rest.
    if selftest:
        ok = cut < 3
        print("selftest:", "FAILS AS EXPECTED" if ok else "DID NOT FAIL")
        return 0 if ok else 1
    if cut < 12 or drop < 25:
        print(f"FAIL: the bed's mains hum survived the mix "
              f"({cut:.1f} dB cut, {drop:.1f} dB below the bed)")
        return 1
    print("PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
