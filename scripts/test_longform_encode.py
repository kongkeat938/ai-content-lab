#!/usr/bin/env python3
"""The long-form builder must keep ONE master encode, on a fast preset.

Measured 2026-11-29 on a real 4K scene (20 s, crf 16, pod 4 vCPU):

    preset      wall    VMAF vs medium
    medium      80 s    100 (reference)
    faster      49 s    96.4
    veryfast    34 s    95.4

The builder used to run three passes at `medium` (shots, crossfades, then the
title overlay). The title now rides in the crossfade graph, so the same clip
costs two passes on `faster`/`veryfast` -- about 2.5x less time for a VMAF loss
under 4 points.

This test runs the REAL builder at 1280x720 with stub inputs and counts the
encodes, so an extra pass or a `medium` preset fails here instead of costing
hours on the rail. It also builds the old three-pass pipeline and requires the
same check to reject it -- a guard that cannot fail proves nothing.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import longform_clip  # noqa: E402
import standard_clip as sc  # noqa: E402

FAST = {"veryfast", "faster", "ultrafast", "superfast"}


def ffprobe(path: str, entries: str) -> str:
    return subprocess.run(["ffprobe", "-v", "error", "-show_entries", entries,
                           "-of", "json", path],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout


def stub_inputs(tmp: str) -> tuple[list[str], str, str]:
    imgs = []
    for i, colour in enumerate(("0x203040", "0x402020")):
        p = os.path.join(tmp, f"scene{i}.png")
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "lavfi", "-i", f"color=c={colour}:s=960x540:d=1",
                        "-frames:v", "1", p], check=True, stdin=subprocess.DEVNULL)
        imgs.append(p)
    narr = os.path.join(tmp, "narr.wav")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "sine=frequency=220:duration=2", narr],
                   check=True, stdin=subprocess.DEVNULL)
    music = os.path.join(tmp, "music.wav")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "sine=frequency=110:duration=2", music],
                   check=True, stdin=subprocess.DEVNULL)
    return imgs, narr, music


def record(calls: list[list[str]]):
    real = sc.ff

    def wrapper(cmd, **kw):
        calls.append([str(c) for c in cmd])
        return real(cmd, **kw)

    return wrapper, real


def encodes(calls: list[list[str]]) -> list[list[str]]:
    return [c for c in calls if "libx264" in c]


def preset_of(cmd: list[str]) -> str:
    return cmd[cmd.index("-preset") + 1]


def check_passes(calls: list[list[str]], scenes: int) -> list[str]:
    """The rule: one master encode on top of the per-shot encodes.

    Returns the problems it found (empty = pass).
    """
    problems = []
    enc = encodes(calls)
    budget = scenes + 1
    if len(enc) > budget:
        problems.append(f"{len(enc)} 4K encodes for {scenes} scenes, budget is {budget} "
                        "(fold a pass into another graph instead of adding one)")
    slow = [preset_of(c) for c in enc if preset_of(c) not in FAST]
    if slow:
        problems.append(f"slow preset(s) {sorted(set(slow))} -- measured 2026-11-29: "
                        "medium costs 80 s per 20 s of 4K, faster 49 s at VMAF 96.4")
    return problems


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        imgs, narr, music = stub_inputs(tmp)

        calls: list[list[str]] = []
        wrapper, real = record(calls)
        sc.ff = wrapper
        try:
            out = os.path.join(tmp, "out.mp4")
            longform_clip.build(imgs, narr, music, "ทดสอบ", "บรรทัดรอง", out, tmp)
        finally:
            sc.ff = real

        problems = check_passes(calls, len(imgs))
        if not os.path.exists(out):
            problems.append("builder produced no file")

        info = json.loads(ffprobe(out, "stream=codec_type,height,width:format=duration") or "{}")
        streams = info.get("streams", [])
        if not any(s.get("codec_type") == "audio" for s in streams):
            problems.append("no audio stream")
        video = [s for s in streams if s.get("codec_type") == "video"]
        if not video or int(video[0].get("height", 0)) != sc.H:
            problems.append(f"height {video[0].get('height') if video else None} != {sc.H}")
        total = sc.duration(narr)
        got = float(info.get("format", {}).get("duration", 0))
        if abs(got - total) > 0.7:
            problems.append(f"duration {got:.2f}s != narration {total:.2f}s")

        if problems:
            print("FAIL: " + "; ".join(problems))
            return 1
        print(f"ok   real builder: {len(encodes(calls))} encodes for {len(imgs)} scenes, presets "
              f"{[preset_of(c) for c in encodes(calls)]}, {got:.2f}s, {sc.W}x{sc.H}")

        # Negative control: the old three-pass pipeline must trip the same rule.
        old: list[list[str]] = []
        wrapper, real = record(old)
        sc.ff = wrapper
        try:
            with tempfile.TemporaryDirectory() as t2:
                shots = sc.shots(imgs, t2)
                pic = os.path.join(t2, "pic.mp4")
                sc.xfade(shots, pic)
                norm = os.path.join(t2, "n.wav")
                subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                                "-i", narr, "-t", "2", "-ar", "48000", "-ac", "2", norm],
                               check=True, stdin=subprocess.DEVNULL)
                sc.finish(pic, norm, "ทดสอบ", "บรรทัดรอง", os.path.join(t2, "o.mp4"), t2)
        finally:
            sc.ff = real
        if not check_passes(old, len(imgs)):
            print("FAIL: the old three-pass pipeline PASSED the encode budget -- "
                  "the check cannot see an extra pass, so it proves nothing")
            return 1
        print(f"ok   REGRESSION: the old three-pass pipeline is rejected "
              f"({len(encodes(old))} encodes)")

    print("PASS test_longform_encode")
    return 0


if __name__ == "__main__":
    sys.exit(main())
