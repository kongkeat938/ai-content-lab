#!/usr/bin/env python3
"""Measure what a viewer feels, without a language model and without a quota.

perceive.py asks a model for an opinion; this measures the two things the model kept
pointing at, in numbers, on the file itself:

    movement   how much the picture changes between seconds (a still image scores ~0)
    dead air   how much of the audio has no speech (every silent stretch is a chance to
               press back)

Both come from ffmpeg, so a rail can run this on every clip for free, forever, and a
threshold can be calibrated against retention instead of guessed.

    python3 scripts/sense.py --file /tmp/sample.mp4 --seconds 300
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys


def _ffmpeg_paths() -> None:
    """Put ffmpeg on PATH without importing static_ffmpeg.

    `import static_ffmpeg` dies here: it imports `progress`, and scripts/progress.py
    shadows that package whenever this directory is on sys.path (measured 2026-12-03).
    Looking for the binary directly sidesteps the collision.
    """
    import glob
    import os
    import shutil
    if shutil.which("ffmpeg"):
        return
    for exe in glob.glob(os.path.expanduser(
            "~/.local/lib/python*/site-packages/static_ffmpeg/bin/*/ffmpeg")):
        os.environ["PATH"] = os.path.dirname(exe) + os.pathsep + os.environ.get("PATH", "")
        return


def _run(cmd: list[str]) -> bytes:
    return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL).stdout


# Calibrated 2026-12-03 on four files measured with this same code:
#   a locked-off still image          median 0.00  <- frozen
#   our dharma long-form (a drift)    median 0.10  <- the builder's 3.5%/minute drift
#   a slow zoom on a textured image   median 1.86  <- plainly moving
#   the rebuilt night compilation     median 0.13  <- the same drift, freshly built
# Re-measured 2026-12-05 on the 98-minute genx long-form: 0.13-0.23 in five windows
# across the file, against 0.00 for one frame repeated for 20 s.
#
# The first version of this file refused anything whose median was under 0.5, which
# called every one of our long-forms a frozen picture. That was wrong: a 3.5%/minute
# drift is real movement (2.2 px/s at 4K), it is simply invisible at 64x36 sampling.
# The honest floor is "no change at all", so the refusal only fires on a true freeze.
FROZEN_EPSILON = 0.02
MOVING_MEDIAN = 0.5   # the label boundary for the report, never the refusal


def movement(path: str, seconds: float, fps: float = 1.0) -> dict:
    """Mean absolute difference between consecutive 64x36 grey frames.

    A locked-off still image is ~0. A slow Ken Burns move is small but clearly above 0.
    A cut is a spike, so the median is reported next to the mean.
    """
    w, h = 64, 36
    raw = _run(["ffmpeg", "-v", "error", "-t", str(seconds), "-i", path,
                "-vf", f"fps={fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"])
    size = w * h
    frames = [raw[i:i + size] for i in range(0, len(raw) - size + 1, size)]
    if len(frames) < 2:
        return {"frames": len(frames), "error": "too few frames decoded"}
    diffs = []
    for a, b in zip(frames, frames[1:]):
        diffs.append(sum(abs(x - y) for x, y in zip(a, b)) / size)
    cuts = [d for d in diffs if d > 25]
    return {"frames": len(frames), "mean_diff": round(statistics.mean(diffs), 2),
            "median_diff": round(statistics.median(diffs), 2),
            "max_diff": round(max(diffs), 1), "cuts": len(cuts),
            "still_seconds": sum(1 for d in diffs if d < FROZEN_EPSILON)}


def dead_air(path: str, seconds: float, noise_db: int = -35, min_gap: float = 1.5) -> dict:
    err = subprocess.run(["ffmpeg", "-v", "info", "-t", str(seconds), "-i", path,
                          "-af", f"silencedetect=noise={noise_db}dB:d={min_gap}",
                          "-f", "null", "-"],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL).stderr
    gaps = [float(m) for m in re.findall(r"silence_duration: ([\d.]+)", err)]
    total = sum(gaps)
    return {"gaps": len(gaps), "longest_s": round(max(gaps), 1) if gaps else 0.0,
            "silent_s": round(total, 1),
            "silent_pct": round(100 * total / seconds, 1) if seconds else None}


def loudness(path: str, seconds: float) -> dict:
    err = subprocess.run(["ffmpeg", "-v", "info", "-t", str(seconds), "-i", path,
                          "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    return {"lufs": float(m[-1]) if m else None}


# Calibrated 2026-12-03 on four files measured with this same code:
#   a locked-off still image          median 0.00  <- frozen
#   our dharma long-form (a drift)    median 0.10  <- the builder's 3.5%/minute drift
#   a slow zoom on a textured image   median 1.86  <- plainly moving
#   the rebuilt night compilation     median 0.13  <- the same drift, freshly built
#
# The first version of this file refused anything whose median was under 0.5, which
# called every one of our long-forms a frozen picture. That was wrong: a 3.5%/minute
# drift is real movement (2.2 px/s at 4K), it is simply invisible at 64x36 sampling.
# The honest floor is "no change at all", so the refusal only fires on a true freeze.
FROZEN_EPSILON = 0.02
MOVING_MEDIAN = 0.5


def freeze_reason(move: dict) -> str | None:
    """The refusal for a picture that never changes, or None.

    One floor for every caller: watch_listen and sense.verdict must not disagree about
    whether our own drift is a frozen picture (measured 2026-12-05: watch_listen used the
    0.5 report label as a gate and refused every long-form at 0.13-0.23).
    """
    if "error" in move:
        return None
    median = move["median_diff"]
    if median < FROZEN_EPSILON:
        return (f"the picture never changes (median frame change {median}); a drift "
                f"scores ~0.1 and a visible zoom ~1.9")
    return None


def verdict(move: dict, air: dict) -> tuple[str, list[str]]:
    """Refuse a frozen picture or a mostly silent file.

    Both are measurable on the file itself, so unlike the model's opinion this can be a
    gate: a viewer pressing play on a still frame sees the same nothing we do.
    """
    if "error" in move:
        return "BLIND", [move["error"]]
    why = []
    frozen = freeze_reason(move)
    if frozen:
        why.append(frozen)
    if (air.get("silent_pct") or 0) > 40:
        why.append(f"{air['silent_pct']}% of the head is silent")
    return ("REFUSED", why) if why else ("OK", [])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--seconds", type=float, default=180.0, help="how much of the head to sense")
    ap.add_argument("--json", metavar="PATH")
    a = ap.parse_args()
    _ffmpeg_paths()
    move = movement(a.file, a.seconds)
    air = dead_air(a.file, a.seconds)
    loud = loudness(a.file, a.seconds)
    print(f"\n{a.file}  (first {a.seconds:.0f}s)")
    if "error" in move:
        print(f"  movement: {move['error']}")
    else:
        print(f"  movement: median {move['median_diff']} / mean {move['mean_diff']} "
              f"| cuts {move['cuts']} | still seconds {move['still_seconds']}/{move['frames']-1}")
    print(f"  dead air: {air['gaps']} gaps, {air['silent_pct']}% silent, "
          f"longest {air['longest_s']}s")
    print(f"  loudness: {loud['lufs']} LUFS")
    state, why = verdict(move, air)
    if "error" not in move:
        median = move["median_diff"]
        kind = ("frozen" if median < FROZEN_EPSILON else
                "moving" if median >= MOVING_MEDIAN else "drifting")
        print(f"  picture : {kind} (median {median}; frozen <{FROZEN_EPSILON}, "
              f"moving >={MOVING_MEDIAN})")
    print(f"  verdict : {state}" + (f" -- {'; '.join(why)}" if why else ""))
    if a.json:
        json.dump({"file": a.file, "seconds": a.seconds, "movement": move,
                   "dead_air": air, "loudness": loud, "state": state, "why": why},
                  open(a.json, "w"), ensure_ascii=False, indent=2)
    return 1 if state == "REFUSED" else 0


if __name__ == "__main__":
    sys.exit(main())
