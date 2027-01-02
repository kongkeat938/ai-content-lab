#!/usr/bin/env python3
"""The 3-act gate must accept a real 3-act script and refuse everything else.

Counting is character-based on purpose: Thai has no word spaces, so `.split()` would call a
300-character paragraph one word. The rate is measured from ramakien_04 (14.1 chars/s), and the old
24-section spec is the negative test -- the gate must refuse it, not be loosened until it passes.
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_pcsev_spec_gate as G  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENTENCE = "ช่างหลวงวาดภาพนี้ด้วยเหตุผลที่คนเดินผ่านมองไม่เห็นมาหลายร้อยปีแล้ว"


def narration(n_chars: int) -> str:
    s = ""
    while len(s) < n_chars:
        s += SENTENCE
    return s[:n_chars]


def good_spec(segments: int = 85, chars_each: int = 85) -> dict:
    acts, segs, k = [], [], 0
    per = [segments // 3 + (1 if i < segments % 3 else 0) for i in range(3)]
    for a in range(3):
        body = []
        for _ in range(per[a]):
            preset = G.PRESETS[k % len(G.PRESETS)]
            if k % 7 == 3:
                preset = G.PRESETS[(k + 1) % len(G.PRESETS)]
            body.append({"segment_id": f"act{a + 1}_seg{len(body) + 1:02d}",
                         "image_id": "mural.jpg",
                         "narration": narration(chars_each) + " [pause 0.5s]",
                         "motion_preset": preset,
                         "focus_x": 0.3 + 0.1 * (k % 3), "focus_y": 0.4,
                         "visual_note": "ชี้จุดบนผนัง"})
            k += 1
        acts.append({"act_number": a + 1, "act_title": f"องก์ {a + 1}", "segments": body})
        segs.extend(body)
    return {"title": "ความลับบนผนังวัดพระแก้วที่ช่างซ่อนไว้",
            "open_loop_question": "ทำไมช่างจึงวาดป่าเหมือนกันทุกห้อง?",
            "acts": acts,
            "shorts_hook_cut": {"source_segment_ids": [segs[0]["segment_id"]],
                                "shorts_title": "ป่าเดียวกันทุกห้อง?"},
            "description": "ไขปริศนาบนผนัง"}


def test_positive_three_act_passes() -> int:
    spec = good_spec()
    bad = G.check(spec)
    print(("ok   " if not bad else "FAIL ") + f"3-act script: {G.report(spec, bad)}"
          + ("" if not bad else f" -- {bad[:2]}"))
    return 0 if not bad else 1


def test_negative_old_spec_is_refused() -> int:
    """ramakien_04 is 24 sections of one image each; the new structure must refuse it."""
    p = os.path.join(REPO, "content/af_longform/ramakien_04/spec.json")
    if not os.path.exists(p):
        print("SKIP ramakien_04 spec not in this checkout")
        return 0
    spec = json.load(open(p, encoding="utf-8"))
    bad = G.check(spec)
    ok = bool(bad) and any("not a 3-act" in b or "act" in b for b in bad)
    print(("ok   " if ok else "FAIL ") + f"old 24-section spec refused ({bad[0] if bad else 'passed!'})")
    return 0 if ok else 1


def test_measured_rate_matches_the_episode() -> int:
    """14.1 chars/s must reproduce ramakien_04's real 1,014.6 s, or every length rule is wrong."""
    p = os.path.join(REPO, "content/af_longform/ramakien_04/spec.json")
    if not os.path.exists(p):
        print("SKIP ramakien_04 spec not in this checkout")
        return 0
    spec = json.load(open(p, encoding="utf-8"))
    n = sum(G.chars(s.get("text", "")) for s in spec.get("sections") or [])
    est = n / G.CHARS_PER_SEC
    ok = abs(est - 1014.6) <= 1014.6 * 0.05
    print(("ok   " if ok else "FAIL ") + f"{n} chars / {G.CHARS_PER_SEC} = {est:.0f} s "
                                        f"vs the real 1014.6 s")
    return 0 if ok else 1


def test_mutations_are_refused() -> int:
    cases = []

    s = good_spec(); s["acts"][1]["segments"][0]["motion_preset"] = "ken_burns"
    cases.append(("unknown preset", s))
    s = good_spec(); s["acts"][0]["segments"][2]["focus_x"] = 1.2
    cases.append(("focus 1.2", s))
    s = good_spec(); s["acts"][0]["segments"][0]["narration"] = "สวัสดีครับ " + narration(80)
    cases.append(("greeting hook", s))
    s = good_spec(); s["acts"].append({"act_number": 4, "act_title": "องก์ 4", "segments": []})
    cases.append(("4 acts", s))
    s = good_spec(segments=30, chars_each=85)
    cases.append(("too short (4 min)", s))
    s = good_spec()
    for seg in s["acts"][0]["segments"][:3]:
        seg["motion_preset"] = "detail_focus"
    cases.append(("preset 3x in a row", s))

    missed = []
    for name, spec in cases:
        if not G.check(spec):
            missed.append(name)
    ok = not missed
    print(("ok   " if ok else "FAIL ") + f"{len(cases)} broken scripts refused"
          + ("" if ok else f" -- missed: {missed}"))
    return 0 if ok else 1


def test_cli_expect_fail_on_the_old_spec() -> int:
    p = os.path.join(REPO, "content/af_longform/ramakien_04/spec.json")
    if not os.path.exists(p):
        print("SKIP ramakien_04 spec not in this checkout")
        return 0
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                     "af_pcsev_spec_gate.py"), p, "--expect-fail"],
                       capture_output=True, text=True)
    d = tempfile.mkdtemp()
    good = os.path.join(d, "good.json")
    json.dump(good_spec(), open(good, "w", encoding="utf-8"), ensure_ascii=False)
    r2 = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                      "af_pcsev_spec_gate.py"), good],
                        capture_output=True, text=True)
    ok = r.returncode == 0 and r2.returncode == 0
    print(("ok   " if ok else "FAIL ") + f"cli: old spec --expect-fail exit {r.returncode}, "
                                        f"good spec exit {r2.returncode}")
    return 0 if ok else 1


def test_keyword_window_and_sleep_rule() -> int:
    """The two rules the 2026-12-28 retention curve put in code must be able to refuse.

    On channel 4 the loss sits inside the first thirty seconds (18-48 points between 0.2 and
    0.5 min), so a Ramakien video that never says its subject inside 20 s has nothing to hold
    the viewer it was recommended to. And the sleep channel's routine phrases do not belong in a
    story, which is a different failure from "bedtime words in a sentence".
    """
    fails = 0

    s = good_spec()
    s["keyword"] = "รามเกียรติ์"                     # never spoken anywhere
    why = " ".join(G.check(s))
    ok = "never spoken" in why
    print(("ok   " if ok else "FAIL ") + f"keyword never spoken refused: {why[:70]}")
    fails += 0 if ok else 1

    s = good_spec()
    s["keyword"] = "รามเกียรติ์"
    late = s["acts"][2]["segments"][0]               # act 3 starts minutes in
    late["narration"] = "รามเกียรติ์" + late["narration"][len("รามเกียรติ์"):]
    why = " ".join(G.check(s))
    ok = "is first spoken at" in why
    print(("ok   " if ok else "FAIL ") + f"keyword past 20 s refused: {why[:70]}")
    fails += 0 if ok else 1

    s = good_spec()
    seg = s["acts"][0]["segments"][0]
    seg["narration"] = "วางมือบนหน้าท้องแล้วนับลมหายใจ" + narration(len(seg["narration"]) - 2)
    why = " ".join(G.check(s))
    ok = "sleep routine" in why
    print(("ok   " if ok else "FAIL ") + f"sleep instruction refused: {why[:70]}")
    fails += 0 if ok else 1

    s = good_spec()
    s["keyword"] = "รามเกียรติ์"
    s["acts"][0]["segments"][0]["narration"] = ("รามเกียรติ์" + s["acts"][0]["segments"][0]
                                                ["narration"])[:len(s["acts"][0]["segments"][0]
                                                                    ["narration"])]
    why = " ".join(G.check(s))
    ok = "keyword" not in why and "sleep routine" not in why
    print(("ok   " if ok else "FAIL ") + f"keyword at 0 s accepted: {why[:70] or 'clean'}")
    fails += 0 if ok else 1
    return fails


if __name__ == "__main__":
    bad = 0
    bad += test_positive_three_act_passes()
    bad += test_keyword_window_and_sleep_rule()
    bad += test_negative_old_spec_is_refused()
    bad += test_measured_rate_matches_the_episode()
    bad += test_mutations_are_refused()
    bad += test_cli_expect_fail_on_the_old_spec()
    sys.exit(1 if bad else 0)
