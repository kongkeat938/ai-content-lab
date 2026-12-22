#!/usr/bin/env python3
"""A voice dir that is missing a piece must stop the build, not fall back to gTTS.

Measured 2026-12-22: run 51042640830 built ramakien_10 with no committed audio, so
`say()` used gTTS, whose Thai voice stops at ~8 kHz. `publish_batch` held the finished
4K file ("audio stops at 7 kHz ... telephone-band") after 45 minutes of rendering.
The fallback is only correct when no voice dir was asked for at all.

Every spec on disk that ships an audio dir is swept, and the refusal is proved by
removing one file from a copy of a real spec.

    python3 scripts/test_af_voice_dir.py
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(HERE, "af_longform_build.py")
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


def run_build(spec: str, voice_dir: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as td:
        return subprocess.run(
            [sys.executable, BUILD, "--spec", spec, "--voice-dir", voice_dir,
             "--out", os.path.join(td, "v.mp4")],
            capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)


def main() -> int:
    specs = sorted(glob.glob(os.path.join(ROOT, "content", "af_longform", "*", "spec.json")))
    check(bool(specs), f"specs found to sweep ({len(specs)})")

    # Every shipped audio dir must hold one file per section -- a half-rendered dir is
    # the state that silently degraded before.
    for spec_path in specs:
        audio = os.path.join(os.path.dirname(spec_path), "audio")
        if not os.path.isdir(audio):
            print(f"skip {os.path.basename(os.path.dirname(spec_path))}: no audio dir")
            continue
        n = len(json.load(open(spec_path, encoding="utf-8"))["sections"])
        missing = [i for i in range(n) if not os.path.exists(os.path.join(audio, f"v{i:02d}.mp3"))]
        check(not missing, f"{os.path.basename(os.path.dirname(spec_path))}: "
                          f"{n} sections, all voiced" + (f" -- missing {missing[:3]}" if missing else ""))

    # The refusal itself: a real spec, one file removed, must exit non-zero before rendering.
    with_audio = [s for s in specs if os.path.isdir(os.path.join(os.path.dirname(s), "audio"))]
    if not with_audio:
        check(False, "a spec with an audio dir exists to prove the refusal")
        return 1
    spec_path = with_audio[0]
    with tempfile.TemporaryDirectory() as td:
        spec = json.load(open(spec_path, encoding="utf-8"))
        spec["sections"] = spec["sections"][:2]
        broken_spec = os.path.join(td, "spec.json")
        json.dump(spec, open(broken_spec, "w", encoding="utf-8"), ensure_ascii=False)
        audio = os.path.join(td, "audio")
        shutil.copytree(os.path.join(os.path.dirname(spec_path), "audio"), audio)
        os.unlink(os.path.join(audio, "v01.mp3"))
        proc = run_build(broken_spec, audio)
        check(proc.returncode != 0, f"a missing v01.mp3 fails the build (rc={proc.returncode})")
        check("v01.mp3" in (proc.stderr or ""), "the message names the missing file")

    # And the control: with every file present the build must not reach for gTTS.
    with tempfile.TemporaryDirectory() as td:
        spec = json.load(open(spec_path, encoding="utf-8"))
        spec["sections"] = spec["sections"][:2]
        ok_spec = os.path.join(td, "spec.json")
        json.dump(spec, open(ok_spec, "w", encoding="utf-8"), ensure_ascii=False)
        audio = os.path.join(td, "audio")
        shutil.copytree(os.path.join(os.path.dirname(spec_path), "audio"), audio)
        proc = run_build(ok_spec, audio)
        check(proc.returncode == 0, f"a complete voice dir builds (rc={proc.returncode})")
        check("gtts" not in (proc.stdout + proc.stderr).lower(), "gTTS was not called")

    if failures:
        print(f"\nFAILED {len(failures)} check(s)")
        return 1
    print("\nPASS: a complete voice dir is used, an incomplete one stops the build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
