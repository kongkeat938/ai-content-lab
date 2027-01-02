#!/usr/bin/env python3
"""A title nobody clicks, or an opening that never says what the title promised, is refused.

Measured 2027-01-02 on ch4 (artifacts/channel/rss_stats.json, 15 uploads in the feed): seven titles
that opened with "ทำไม..." averaged 71 views and eight short concrete titles averaged 304. The three
best uploads (1,299 / 365 / 362) all named the object; the 22-111 view uploads were 50-75 character
questions. Autocomplete (artifacts/channel/demand.json) shows the audience types scene names and
"เต็มเรื่อง", never the question, so a long title must carry a phrase somebody would search.

The opening rule comes from the same channel's own timeline: the 2027-01-01 episode told the viewer to
lie down and breathe for 76 s before naming the story, and keep2m runs 11-44% against a 40% target.

The rules are proved on fixtures (so each one can fail) and then on a full spec that passes every
other rule (so the rule under test is what is measured, not the syntax).

    python3 scripts/test_af_pcsev_spec_gate_title.py    # exit 0 = the title gate holds
"""
from __future__ import annotations

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _load():
    path = os.path.join(HERE, "af_pcsev_spec_gate.py")
    spec = importlib.util.spec_from_file_location("af_pcsev_spec_gate", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G = _load()


def valid_spec(title: str, chars: int = 74, subject: str = "รามเกียรติ์") -> dict:
    """A spec that passes every non-title, non-opening rule: 3 acts, 6.0 s segments, 9.0 min total."""
    acts = []
    for ai in range(3):
        segs = []
        for si in range(30):
            segs.append({
                "segment_id": f"a{ai + 1}s{si + 1}",
                "narration": subject + "ก" * chars,
                "motion_preset": G.PRESETS[(ai * 30 + si) % len(G.PRESETS)],
                "image_id": f"img{si % 2}",
                "focus_x": 0.5,
                "focus_y": 0.5,
            })
        acts.append({"act_number": ai + 1, "act_title": f"องก์ {ai + 1}", "segments": segs})
    return {"title": title, "acts": acts, "open_loop_question": "ภาพนี้ซ่อนอะไรไว้"}


def main() -> int:
    fails = []

    # The channel's own winners must keep passing.
    for t in ("กำแพงที่ไม่มีกรอบ", "สิบเศียรในชื่อ หน้าเดียวในภาพ",
              "หนุมานจับนางเบญจกาย — ภาพเดียวเล่าทั้งศึก"):
        if G.title_problems(t):
            fails.append(f"a measured winner is refused: {t!r} -> {G.title_problems(t)}")

    # Each rule must be able to fail.
    if not G.title_problems("ทำไมภาพรามเกียรติ์จึงมีลิงหลายสี"):
        fails.append("a question-opener title passed")
    if not G.title_problems("ระเบียงคด 178 ห้อง: รามเกียรติ์ทั้งเรื่องอยู่บนกำแพงเดียวและนี่คือชื่อที่ยาวเกิน"):
        fails.append("a title over the character cap passed")
    if not G.title_problems("ภาพที่ไม่มีเงาและไม่มีระยะใกล้ไกลในงานจิตรกรรมไทยโบราณ"):
        fails.append("a long title with no searchable phrase passed")

    # The opening: ch4's real 2027-01-01 opener (a body scan) must be refused, a cold open must pass.
    body_scan = ("เอนลงให้สบาย ปล่อยไหล่ทั้งสองข้างให้ผ่อนคลาย หายใจเข้าลึกๆช้าๆ แล้วปล่อยลมออกทางปาก "
                 "คืนนี้เราจะเล่าเรื่องหนึ่งให้ฟัง เรื่องของดอกกุหลาบ กับความรักที่ทำให้เจ็บปวด")
    if not G.opening_problems("มัทนะพาธา ความเจ็บปวดแห่งความรัก", body_scan):
        fails.append("a sleep/relaxation opener passed")
    cold_open = ("เรื่องนี้ชื่อมัทนะพาธา เทวดาองค์หนึ่งรักนางฟ้าคนหนึ่งจนสาปให้นางเป็นกุหลาบ "
                 "แต่มีเงื่อนไขข้อหนึ่งที่ทำให้ทุกคนแพ้")
    if G.opening_problems("มัทนะพาธา ความเจ็บปวดแห่งความรัก", cold_open):
        fails.append(f"a cold open was refused: {G.opening_problems('มัทนะพาธา ความเจ็บปวดแห่งความรัก', cold_open)}")
    # A spec whose first 20 s never names the subject is refused.
    mute = valid_spec("รามเกียรติ์เต็มเรื่อง อยู่ในภาพเดียว", subject="ก")
    if not any("20" in b or "says" in b for b in G.check(mute)):
        fails.append("a spec that never names the title subject in the first 20 s passed")

    # A full spec with a good title passes; the same spec with a bad title is refused on the title.
    spec = valid_spec("รามเกียรติ์เต็มเรื่อง อยู่ในภาพเดียว")
    other = [b for b in G.check(spec) if "title" not in b.lower()]
    if other:
        fails.append(f"the fixture spec fails on non-title rules: {other[:2]}")
    bad = G.check(valid_spec("ทำไมภาพรามเกียรติ์วัดพระแก้วจึงมีเขาหินและถ้ำคั่นทุกตอน"))
    if not any("title" in b.lower() for b in bad):
        fails.append("a full spec with a question title was not refused on its title")

    for f in fails:
        print(f"FAIL: {f}")
    print(f"{len(fails)} failure(s)" if fails else "OK: the title gate holds")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
