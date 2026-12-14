#!/usr/bin/env python3
"""The edition number belongs to the channel, not to one base sentence.

Measured 2026-12-14: genx had live "ฉบับที่ 2", "ฉบับที่ 3" and "ฉบับที่ 4" under the
90-minute title. Two fresh 60-minute builds used a different base sentence, and
unique_title started numbering again at 2, so the channel would have carried two
"ฉบับที่ 2" and two "ฉบับที่ 3".
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import add_release_to_manifest as m  # noqa: E402

LIVE = [
    {"title": "ข้อคิดชีวิต 90 นาที ฟังแล้วใจเบาลง · ฉบับที่ 2"},
    {"title": "ข้อคิดชีวิต 90 นาที ฟังแล้วใจเบาลง · ฉบับที่ 3"},
    {"title": "ข้อคิดชีวิต 90 นาที ฟังแล้วใจเบาลง · ฉบับที่ 4"},
]


def check(name, got, want):
    if got != want:
        raise SystemExit(f"FAIL {name}: got {got!r}, want {want!r}")
    print(f"  OK {name}")


check("a free title is left alone", m.unique_title("a new sentence", LIVE), "a new sentence")
check("a used edition number is renumbered", m.unique_title("z · ฉบับที่ 3", LIVE), "z · ฉบับที่ 5")
check(
    "a different base still takes the next free number",
    m.unique_title("ข้อคิดชีวิต 60 นาที · ฉบับที่ 2", LIVE),
    "ข้อคิดชีวิต 60 นาที · ฉบับที่ 5",
)
check(
    "the same title twice is numbered",
    m.unique_title("ข้อคิดชีวิต 90 นาที ฟังแล้วใจเบาลง · ฉบับที่ 2", LIVE),
    "ข้อคิดชีวิต 90 นาที ฟังแล้วใจเบาลง · ฉบับที่ 5",
)
check("an empty manifest keeps the title", m.unique_title("t · ฉบับที่ 2", []), "t · ฉบับที่ 2")
print("OK test_manifest_series")
