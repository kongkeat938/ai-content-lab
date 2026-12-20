#!/usr/bin/env python3
"""Every path that uploads must ask the gate first.

Measured 2026-12-05: the gate was wired into publish_shorts.py and publish_youtube.py, but the
PCSEV long-form rail publishes through publish_batch.py, so a 20-minute file went live
(https://youtu.be/mVAyEh9p0NA) without anything watching it. A rule enforced in two of three
publishers is not a rule, so this test walks every script that calls videos().insert and requires an
upload_gate.precheck() call above it -- precheck is the 4K + sound + watched check in one.

    python3 scripts/test_every_publisher_gates.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def publishers() -> list[str]:
    out = []
    for name in sorted(os.listdir(HERE)):
        if not name.endswith(".py") or name.startswith("test_"):
            continue
        text = open(os.path.join(HERE, name), encoding="utf-8").read()
        if "videos().insert" in text:
            out.append(name)
    return out


def main() -> int:
    fails = []
    found = publishers()
    for name in found:
        text = open(os.path.join(HERE, name), encoding="utf-8").read()
        gate_at = max(text.find("precheck"), text.find("review_problems"))
        upload_at = text.find("videos().insert")
        if "upload_gate" not in text:
            fails.append(f"{name} uploads without importing upload_gate")
        elif gate_at < 0 or gate_at > upload_at:
            fails.append(f"{name} calls videos().insert before asking the gate (precheck)")
        # YouTube's Altered or Synthetic disclosure is write-only (videos.list never
        # returns it), so the only way to know a clip is labelled is that the insert
        # body carried the flag. Measured 2026-12-19: 726 uploads, not one labelled.
        flag_at = text.find("containsSyntheticMedia")
        if flag_at < 0:
            fails.append(f"{name} uploads without containsSyntheticMedia (no AI label)")
        elif flag_at > upload_at:
            fails.append(f"{name} sets containsSyntheticMedia after videos().insert")
    if not found:
        fails.append("no publisher was found -- this test would pass while every clip is ungated")

    for f in fails:
        print("FAIL:", f)
    if fails:
        return 1
    print(f"every publisher asks the gate first: {', '.join(found)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
