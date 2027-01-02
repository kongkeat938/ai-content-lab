#!/usr/bin/env python3
"""The gate a 3-act script must pass before a single frame is rendered.

Counting is the part that goes wrong quietly. Thai has no spaces between words, so `.split()` says a
300-character paragraph is one word; the gate therefore counts **characters that are actually spoken**
-- whitespace and `[pause 0.5s]` markers removed -- against the rate the channel actually speaks at.
That rate is measured, not assumed: ramakien_04 ran 14,305 characters in 1,014.6 s of video, which is
**14.1 characters per second** (read from `content/ch4_publish.json` and that episode's spec).

    python3 scripts/af_pcsev_spec_gate.py content/pcsev_ep07_spec.json
    python3 scripts/af_pcsev_spec_gate.py old.json --expect-fail   # a negative test

Exit 0 = the spec may be rendered, 1 = it may not, 2 = the gate could not read its input.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

CHARS_PER_SEC = 14.1  # ramakien_04: 14,305 chars / 1,014.6 s
SEG_SEC = (5.0, 7.0)
EPISODE_MIN_SEC = 8 * 60
EPISODE_MAX_SEC = 10 * 60
TOLERANCE = 0.10
PRESETS = ("wide_zoom_in", "detail_focus", "pan_l2r", "zoom_out_reveal")
FOCUS_SAFE = (0.15, 0.85)
TITLE_MAX = 45  # measured 2027-01-02 (artifacts/channel/rss_stats.json): 20-35 char titles
# averaged 304 views, 75-char question titles averaged 71. The old 75 left room for nothing good.
DEMAND_WORDS = ("รามเกียรติ์", "วัดพระแก้ว", "จิตรกรรม", "หนุมาน", "พระราม", "สีดา",
                "ทศกัณฐ์", "เบญจกาย", "มัจฉานุ", "นารายณ์")
QUESTION_OPENERS = ("ทำไม", "ทําไม", "เพราะอะไร", "อย่างไร")
OPENING_SEC = 20.0  # the window the retention data is about: keep2m is decided here
SLEEP_OPENERS = ("เอนลง", "ปล่อยไหล่", "หายใจเข้า", "หายใจออก", "ผ่อนคลาย", "หลับตา",
                 "ปล่อยให้หลับ", "ไม่ต้องตั้งใจฟัง", "ถ้าจะหลับ", "สังเกตตัวเอง",
                 "ปล่อยลมออก", "ค่อยๆคลาย")
GREETINGS = ("สวัสดี", "ยินดีต้อนรับ", "ชาวช่อง", "วันนี้เราจะมาเล่า", "สวัสดีครับ")

# Measured 2026-12-28 (`retention_curve.py`, channel 4): the 8 long-forms hold 12-44% at two
# minutes and lose 18-48 points between 0.2 and 0.5 minutes. The loss on THIS channel is inside
# the first thirty seconds, so the promise has to be spoken there: the keyword by 20 s.
KEYWORD_BY_SEC = 20.0
DEFAULT_KEYWORD = "รามเกียรติ์"

# The sleep channel's script shape is not this channel's. These are imperative phrases from a
# bedtime routine, not words that merely occur in a story ("ลมหายใจก็ปลิวได้" is gold leaf,
# "การวางมือให้อยู่ในระดับต่ำ" is posture in the mural) -- measured across the 30 Ramakien specs:
# none of them opens a sleep routine, so the rule refuses the shape, not the vocabulary.
SLEEP_INSTRUCTIONS = ("วางมือบน", "วางฝ่ามือ", "สูดลมหายใจ", "หายใจเข้าลึก", "ผ่อนคลายร่างกาย",
                      "หลับตาลงนอน", "เข้านอนได้แล้ว", "คืนนี้ขอให้หลับ", "เอนหลังลง")
ACTS_REQUIRED = 3
PAUSE = re.compile(r"\[pause[^\]]*\]", re.IGNORECASE)


def spoken(text: str) -> str:
    """What a viewer actually hears: no pause markers, no whitespace."""
    return re.sub(r"\s+", "", PAUSE.sub("", text or ""))


def chars(text: str) -> int:
    return len(spoken(text))


def seconds_for(text: str) -> float:
    return round(chars(text) / CHARS_PER_SEC, 2)


def words(text: str) -> int:
    """Words for the report only. Never the pass/fail rule -- see the module docstring."""
    try:
        from pythainlp.tokenize import word_tokenize
        return len([w for w in word_tokenize(spoken(text), keep_whitespace=False) if w.strip()])
    except Exception:
        return -1


def title_problems(title: str) -> list[str]:
    """The title rules the channel's own numbers produced (2027-01-02).

    Seven uploads that opened with "ทำไม..." averaged 71 views; eight short concrete titles averaged
    304, and the three best (1,299 / 365 / 362) all named the object instead of asking about it. The
    audience types scene names and "เต็มเรื่อง" into search, never the question (autocomplete,
    artifacts/channel/demand.json).
    """
    bad = []
    title = (title or "").strip()
    if len(title) > TITLE_MAX:
        bad.append(f"title is {len(title)} chars (max {TITLE_MAX})")
    if "ฉบับที่" in title:
        bad.append("title carries 'ฉบับที่ N', which the channel does not use")
    if title.startswith(QUESTION_OPENERS):
        bad.append("title opens with a question word; the measured winners name the object instead "
                   "(71 vs 304 mean views, 2027-01-02)")
    # A short evocative title is allowed to skip the search phrase: "กำแพงที่ไม่มีกรอบ" (17 chars) is
    # the channel's best upload at 1,299 views. What is not allowed is a long title that carries no
    # phrase anyone would type -- those are the 22-111 view uploads.
    if len(title) > 30 and not any(w in title for w in DEMAND_WORDS):
        bad.append("a title over 30 chars must carry a phrase the audience searches "
                   f"({', '.join(DEMAND_WORDS)})")
    return bad


def opening_problems(title: str, narration: str) -> list[str]:
    """The first 20 seconds decide keep2m, and ch4's opening is a body scan.

    Measured on the 2027-01-01 episode (episodes/ep02_manthana_phatha/timing.json): 0.0-25 s told the
    viewer to lie down, soften their shoulders and breathe, 25-76 s was a full body scan, and the story
    was first named at 1:16. keep2m on ch4 runs 11-44% against a 40% target, so most viewers leave
    before the video says what it is about. A title promises one thing and the opening delivers another.

    Two rules, both measurable from the text:
      - within the first 20 s, the narration must name the subject the title names;
      - within those 20 s it must not open with sleep/relaxation language.
    """
    bad = []
    spoken_head = spoken(narration)
    window = spoken_head[:int(OPENING_SEC * CHARS_PER_SEC)]
    subject = [w for w in DEMAND_WORDS if w in (title or "")]
    if subject and not any(w in window for w in subject):
        bad.append(f"the first {int(OPENING_SEC)} s never says {subject[0]!r}, which the title promises")
    for g in SLEEP_OPENERS:
        if window.startswith(g) or (g in window[:60]):
            bad.append(f"the first {int(OPENING_SEC)} s opens with relaxation/sleep language ({g!r}); "
                       f"name the subject and the stake first")
            break
    return bad


def check(spec: dict, images: list[str] | None = None) -> list[str]:
    """Every reason the spec may not be rendered. Empty list means it may."""
    bad: list[str] = []
    acts = spec.get("acts")
    if not isinstance(acts, list):
        return ["no `acts` list: this is not a 3-act script"]
    if len(acts) != ACTS_REQUIRED:
        bad.append(f"{len(acts)} act(s); the channel's structure is exactly {ACTS_REQUIRED}")
    numbers = [a.get("act_number") for a in acts if isinstance(a, dict)]
    if sorted(n for n in numbers if isinstance(n, int)) != [1, 2, 3]:
        bad.append(f"act_number must be 1,2,3 -- got {numbers}")

    seg_ids: set[str] = set()
    total_chars = 0
    prev_preset, run = None, 0
    for ai, act in enumerate(acts):
        if not isinstance(act, dict):
            bad.append(f"act {ai + 1} is not an object")
            continue
        if not str(act.get("act_title") or "").strip():
            bad.append(f"act {ai + 1} has no act_title")
        segs = act.get("segments") or []
        if not segs:
            bad.append(f"act {ai + 1} has no segments")
        for si, seg in enumerate(segs):
            tag = f"act{ai + 1}_seg{si + 1}"
            sid = str(seg.get("segment_id") or "")
            if not sid:
                bad.append(f"{tag}: no segment_id")
            elif sid in seg_ids:
                bad.append(f"{tag}: duplicate segment_id {sid}")
            seg_ids.add(sid)
            n = chars(seg.get("narration", ""))
            total_chars += n
            lo = int(SEG_SEC[0] * CHARS_PER_SEC * (1 - TOLERANCE))
            hi = int(SEG_SEC[1] * CHARS_PER_SEC * (1 + TOLERANCE))
            if not (lo <= n <= hi):
                bad.append(f"{tag}: {n} spoken chars ~ {seconds_for(seg.get('narration', ''))} s, "
                           f"outside {SEG_SEC[0]:.0f}-{SEG_SEC[1]:.0f} s ({lo}-{hi} chars)")
            preset = seg.get("motion_preset")
            if preset not in PRESETS:
                bad.append(f"{tag}: motion_preset {preset!r} is not one of {list(PRESETS)}")
            run = run + 1 if preset == prev_preset else 1
            prev_preset = preset
            if run > 2:
                bad.append(f"{tag}: {preset} repeated {run} segments in a row (max 2)")
            for axis in ("focus_x", "focus_y"):
                v = seg.get(axis)
                if not isinstance(v, (int, float)) or not 0.0 <= float(v) <= 1.0:
                    bad.append(f"{tag}: {axis}={v!r} is not in 0.0-1.0")
                elif not FOCUS_SAFE[0] <= float(v) <= FOCUS_SAFE[1]:
                    bad.append(f"{tag}: {axis}={v} is outside {FOCUS_SAFE} -- zoompan will crop past "
                               f"the frame")
            img = seg.get("image_id")
            if not img:
                bad.append(f"{tag}: no image_id")
            elif images and str(img) not in images:
                bad.append(f"{tag}: image_id {img!r} is not in the given image set")

    total_sec = total_chars / CHARS_PER_SEC
    lo = EPISODE_MIN_SEC * (1 - TOLERANCE)
    hi = EPISODE_MAX_SEC * (1 + TOLERANCE)
    if not (lo <= total_sec <= hi):
        bad.append(f"episode is {total_chars} chars ~ {total_sec / 60:.1f} min, outside "
                   f"{EPISODE_MIN_SEC // 60}-{EPISODE_MAX_SEC // 60} min")

    title = str(spec.get("title") or "")
    bad.extend(title_problems(title))

    first = ""
    for act in acts:
        if isinstance(act, dict) and (act.get("segments") or []):
            first = str(act["segments"][0].get("narration") or "")
            break
    head = spoken(first)[:40]
    for g in GREETINGS:
        if head.startswith(g):
            bad.append(f"the first 15 s opens with a greeting ({g!r}); open on the puzzle instead")
            break
    all_narration = " ".join(str(seg.get("narration") or "")
                             for act in acts if isinstance(act, dict)
                             for seg in (act.get("segments") or []))
    bad.extend(opening_problems(str(spec.get("title") or ""), all_narration))
    if not str(spec.get("open_loop_question") or "").strip():
        bad.append("no open_loop_question: the hook has nothing to hold the viewer for")

    # Only enforce when the video's own subject is known: `keyword` in the spec, or a title that
    # names the epic. Otherwise this rule would refuse a spec for a different work, which is a
    # false alarm -- and a guard that cries wolf gets switched off.
    keyword = str(spec.get("keyword") or "").strip()
    if not keyword and DEFAULT_KEYWORD in str(spec.get("title") or ""):
        keyword = DEFAULT_KEYWORD
    elapsed = 0.0
    for act in acts if keyword else []:
        for seg in (act.get("segments") or []) if isinstance(act, dict) else []:
            text = str(seg.get("narration") or "")
            hit = spoken(text).find(spoken(keyword))
            if hit >= 0:
                if elapsed + hit / CHARS_PER_SEC > KEYWORD_BY_SEC:
                    bad.append(f"the keyword {keyword!r} is first spoken at "
                               f"{elapsed + hit / CHARS_PER_SEC:.1f} s, past the "
                               f"{KEYWORD_BY_SEC:.0f} s the retention curve allows")
                break
            elapsed += chars(text) / CHARS_PER_SEC
        else:
            continue
        break
    else:
        if keyword:
            bad.append(f"the keyword {keyword!r} is never spoken -- a viewer who searched for it "
                       f"cannot tell this is the video they wanted")

    for act in acts:
        for si, seg in enumerate((act.get("segments") or []) if isinstance(act, dict) else []):
            text = str(seg.get("narration") or "")
            for phrase in SLEEP_INSTRUCTIONS:
                if phrase in text:
                    bad.append(f"segment {seg.get('segment_id') or si}: opens a sleep routine "
                               f"({phrase!r}) -- this channel tells a story, it does not put "
                               f"anyone to bed")

    shorts = spec.get("shorts_hook_cut") or {}
    for sid in shorts.get("source_segment_ids") or []:
        if sid not in seg_ids:
            bad.append(f"shorts_hook_cut references unknown segment {sid!r}")
    return bad


def report(spec: dict, bad: list[str]) -> str:
    acts = spec.get("acts") or []
    segs = [s for a in acts if isinstance(a, dict) for s in (a.get("segments") or [])]
    total = sum(chars(s.get("narration", "")) for s in segs)
    wc = sum(max(0, words(s.get("narration", ""))) for s in segs)
    return (f"{len(acts)} acts, {len(segs)} segments, {total} spoken chars "
            f"~ {total / CHARS_PER_SEC / 60:.1f} min"
            + (f", {wc} Thai words (report only)" if wc else ""))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--images", nargs="*", default=[])
    ap.add_argument("--expect-fail", action="store_true",
                    help="exit 0 only if the spec is refused (a negative test)")
    a = ap.parse_args(argv)
    try:
        spec = json.load(open(a.spec, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"2: cannot read {a.spec}: {e}", file=sys.stderr)
        return 2
    bad = check(spec, a.images or None)
    print(report(spec, bad))
    for b in bad:
        print(f"  REFUSED: {b}")
    if not bad:
        print("PASS: this script may be rendered")
    if a.expect_fail:
        return 0 if bad else 1
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
