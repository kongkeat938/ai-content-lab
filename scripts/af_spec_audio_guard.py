#!/usr/bin/env python3
"""Refuse a dispatch when the narration does not match the spec.

`content/af_longform/<ep>/audio` is a filename-keyed cache: editing a spec's text reuses the old
mp3s, and adding a section fails the build with "voice dir ... has no v13.mp3" (measured
2026-12-29: four builds for one episode). The same files decide the two numbers `qa_gate` judges --
the episode length (sum of sections) and the hook (section 1) -- so both are checked here, before
a 45-minute render is spent.

Exit 0 = safe to dispatch, 1 = refused (reasons printed), 2 = cannot read the inputs.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

MIN_SEC = 600.0
HOOK_MIN_SEC = 2.0
HOOK_MAX_SEC = 30.0


def check(sections: int, durations: list[float], min_sec: float = MIN_SEC,
          hook: tuple[float, float] = (HOOK_MIN_SEC, HOOK_MAX_SEC)) -> tuple[bool, list[str]]:
    """Pure verdict: the narration must cover every section and pass both qa_gate numbers."""
    reasons: list[str] = []
    if sections <= 0:
        reasons.append("spec has no sections")
    if len(durations) != sections:
        reasons.append(f"narration covers {len(durations)} of {sections} sections "
                       f"(re-render: scripts/af_render_voice.py --spec <spec>)")
    total = sum(durations)
    if durations and total < min_sec:
        reasons.append(f"narration is {total:.1f}s, under the {min_sec:.0f}s floor "
                       f"(qa_gate blocks anything under 10 min)")
    if durations and not (hook[0] <= durations[0] <= hook[1]):
        reasons.append(f"hook (section 1) is {durations[0]:.1f}s, outside "
                       f"{hook[0]:.0f}-{hook[1]:.0f}s -- split section 1")
    return (not reasons, reasons)


def duration_of(path: str) -> float:
    ff = shutil.which("ffprobe")
    if not ff:
        raise SystemExit(f"2: no ffprobe to measure {path}")
    r = subprocess.run([ff, "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise SystemExit(f"2: cannot read duration of {path}")
    return float(r.stdout.strip())


def measure(spec_path: str, audio_dir: str = "") -> dict:
    spec = json.load(open(spec_path, encoding="utf-8"))
    sections = spec["sections"]
    d = audio_dir or os.path.join(os.path.dirname(os.path.abspath(spec_path)), "audio")
    present = [os.path.join(d, f"v{i:02d}.mp3") for i in range(len(sections))]
    durations = [duration_of(p) for p in present if os.path.exists(p)]
    spec_m = os.path.getmtime(spec_path)
    stale = [os.path.basename(p) for p in present
             if os.path.exists(p) and os.path.getmtime(p) < spec_m]
    return {"spec": spec_path, "audio_dir": d, "sections": len(sections),
            "durations": durations, "audio_older_than_spec": stale}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--audio-dir", default="")
    ap.add_argument("--min-sec", type=float, default=MIN_SEC)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        m = measure(a.spec, a.audio_dir)
    except (OSError, ValueError, KeyError) as e:
        print(f"2: cannot read {a.spec}: {e}", file=sys.stderr)
        return 2
    ok, reasons = check(m["sections"], m["durations"], a.min_sec)
    # A timestamp is a hint, not a verdict: a fresh clone checks out in arbitrary order, so mtime
    # alone refused an episode that had already passed (measured 2026-12-29 on ramakien_13).
    warnings = []
    if m["audio_older_than_spec"]:
        warnings.append(f"{len(m['audio_older_than_spec'])} mp3 file(s) are older than the spec -- "
                        f"re-check that the narration still matches the text")
    total = sum(m["durations"])
    if a.json:
        print(json.dumps({**m, "total_sec": round(total, 1), "ok": ok,
                          "reasons": reasons, "warnings": warnings}, ensure_ascii=False))
    else:
        hook = m["durations"][0] if m["durations"] else 0.0
        print(f"{'OK' if ok else 'REFUSED'}: {m['sections']} sections, total {total:.1f}s, "
              f"hook {hook:.1f}s")
        for r in reasons:
            print(f"  - {r}")
        for w in warnings:
            print(f"  ! {w}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
