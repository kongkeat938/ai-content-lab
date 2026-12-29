#!/usr/bin/env python3
"""Refuse a title/description that would hurt the channel before it is uploaded.

Owner's ruling (K, 2026-12-29), after reading both channel pages: the Shorts
descriptions carried a hire link ("ต้องการคลิปแนวนี้สำหรับช่องคุณ? ดูราคา →"), titles were
cut mid-word ("...บนหน้าท้องของคุณในตอ"), descriptions leaked English slugs
("บทที่ผ่านมา: open · body · breath"), a title said 90 minutes while the file was 86,
and a genx Short pointed at the dharma long-form. Every one of those is a
reused/mass-produced signal on a channel that lives or dies by YPP.

Two severities, because only some rules are safe to enforce on the rail today:
  fatal  -- the sales link and a cross-channel video id. Both are unambiguous: there is
            no correct way to ship them on these two channels.
  warn   -- truncation, slug lists, minute mismatch, banned openers. They need a rewrite
            of the text, not a refusal, so the rail records them instead of stopping.

The guard must be able to FAIL: scripts/test_metadata_guard.py feeds each rule a bad
item and demands a refusal.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

FATAL, WARN = "fatal", "warn"

SALES = ("portfolio/", "issues/new?template=hire", "ต้องการคลิปแนวนี้", "จ้างตัดคลิป",
         "ดูราคา →", "hire me", "ai-content-lab/", "สนใจจ้าง", "จ้างทำคลิป", "รับจ้างทำคลิป",
         "รับทำคลิป")

# A Thai cluster is a base consonant plus optional marks. A slice that lands inside one
# leaves either a bare mark/vowel at the end, or a leading vowel (เ แ โ ใ ไ) at the start.
THAI_MARKS = "\u0e31\u0e34-\u0e3a\u0e47-\u0e4e"
# A tone mark at the end is only a cut when it sits on a bare consonant ("น่"); after a
# vowel it closes a real word ("อยู่", "ได้"). Measured 2026-12-29: the flat mark rule
# refused "คืนนี้ใจยังหนักอยู่", which is a complete title.
# Only these endings cannot close a Thai word: a tone mark sitting on a bare consonant
# ("น่"), sara-a and mai-taikhu (never final), and a leading vowel with nothing after it
# ("ทดสอบเ"). Vowel-final words such as "อยู่" and "ได้" are complete.
THAI_CONSONANTS = "\u0e01-\u0e2e"
LEADING_VOWELS = "\u0e40\u0e41\u0e42\u0e43\u0e44"
ORPHAN_TAIL = re.compile(rf"[\u0e31\u0e47]$|[{LEADING_VOWELS}]$")


def tail_cut(title: str) -> bool:
    """True when the title cannot end a Thai word where it stops.

    A tone mark on a bare consonant ("น่") is a cut; on a vowel ("อยู่") or after a
    leading vowel ("ได้") the syllable is complete. Measured 2026-12-29: a flat
    "ends with a mark" rule refused "คืนนี้ใจยังหนักอยู่" and "ได้", both real titles.
    """
    if not title:
        return False
    last = title[-1]
    if ORPHAN_TAIL.search(title):
        return True
    if last in "\u0e48\u0e49\u0e4a\u0e4b":
        if len(title) < 2 or not re.match(rf"[{THAI_CONSONANTS}]", title[-2]):
            return False
        return not (len(title) >= 3 and title[-3] in LEADING_VOWELS)
    return False
ORPHAN_HEAD = re.compile(rf"^[{THAI_MARKS}]")

SLUG_LIST = re.compile(r"(?:[a-z][a-z_]{2,})(?:\s*·\s*[a-z][a-z_]{2,})+")
MINUTES = re.compile(r"(\d{1,3})\s*นาที")

OPENERS = {
    "genx": ("คุณมีสิทธิ์", "คุณไม่ต้อง", "คุณอนุญาตให้ตัวเอง"),
    "dharma": ("วางมือ", "สูดลมหายใจ", "คว่ำมือ", "คลายมือ"),
}
OPENERS_COMMON = ("สวัสดีครับ", "ยินดีต้อนรับ", "สวัสดีค่ะ")

VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})")


def _owner_map(ch1: str, ch2: str) -> dict[str, str]:
    """video id -> channel slug, read from the two publish manifests."""
    owners: dict[str, str] = {}
    for slug, path in (("genx", ch1), ("dharma", ch2)):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        for v in (data.get("videos") or data or []):
            vid = v.get("video_id") or v.get("id") if isinstance(v, dict) else None
            if not vid:
                continue
            owners[vid] = "AMBIGUOUS" if vid in owners and owners[vid] != slug else slug
    return owners


# K, 2026-12-29: a sleep channel must never promise the opposite of sleep. "หลับช้า" and
# "ตื่นง่าย" read as a benefit in a test video and as a threat on a channel about falling
# asleep. Fatal, because no wording fix keeps the promise while saying it.
SLEEP_ANTI_GOAL = ("หลับช้า", "ตื่นง่าย")


def check(title: str, description: str = "", duration_sec: float | None = None,
          channel: str = "", owners: dict[str, str] | None = None,
          source: str = "", script: str = "") -> list[tuple[str, str, str]]:
    """Every problem found, as (severity, rule, detail). Empty list means clean."""
    found: list[tuple[str, str, str]] = []
    text = f"{title}\n{description}"

    low = text.lower()
    for needle in SALES:
        if needle.lower() in low:
            found.append((FATAL, "sales_link",
                          f"'{needle}' sells a service inside a channel description"))

    for vid in VIDEO_ID.findall(description or ""):
        owner = (owners or {}).get(vid, "unknown")
        if owner in ("AMBIGUOUS",) or (owner not in ("unknown", channel)):
            found.append((FATAL, "cross_channel_link",
                          f"video {vid} is {owner}, description is on {channel}"))

    # A hard slice is only detectable against the text it was cut from: "...ในตอ" is a
    # complete-looking syllable, so no character rule can see the missing "นนี้".
    if source and title and title != source and source.startswith(title) \
            and re.match(r"[\u0e00-\u0e7f]", source[len(title)]):
        found.append((WARN, "truncated_thai",
                      f"title is a slice of the source at char {len(title)}, mid-word"))
    if title and (tail_cut(title) or ORPHAN_HEAD.search(title)):
        found.append((WARN, "truncated_thai",
                      "the title ends or starts inside a Thai cluster (cut mid-word)"))
    if len(title) > 75:
        found.append((WARN, "title_length", f"title is {len(title)} chars, limit 75"))

    if SLUG_LIST.search(description or ""):
        found.append((WARN, "english_slug",
                      "description carries a '·'-separated list of English identifiers"))

    if channel == "dharma":
        spoken = f"{title}\n{script}"
        for phrase in SLEEP_ANTI_GOAL:
            if phrase in spoken:
                found.append((FATAL, "sleep_anti_goal",
                              f"'{phrase}' contradicts falling asleep"))

    m = MINUTES.search(title or "")
    if m and duration_sec:
        real = duration_sec / 60.0
        if abs(int(m.group(1)) - real) > 1.0:
            found.append((WARN, "minute_mismatch",
                          f"title says {m.group(1)} min, file is {real:.1f} min"))

    head = (title or "")[:30] + (description or "")[:60]
    banned = OPENERS.get(channel, ()) + OPENERS_COMMON
    for phrase in banned:
        if head.startswith(phrase) or (description or "").startswith(phrase):
            found.append((WARN, "banned_opener", f"opens with '{phrase}'"))
            break
    return found


def refused(problems: list[tuple[str, str, str]]) -> bool:
    return any(sev == FATAL for sev, _rule, _d in problems)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--item", help="JSON file with title/description/duration_sec/channel")
    ap.add_argument("--title", default="")
    ap.add_argument("--description", default="")
    ap.add_argument("--duration-sec", type=float)
    ap.add_argument("--channel", default="", choices=["genx", "dharma", ""])
    ap.add_argument("--source", default="", help="the full text the title was cut from")
    ap.add_argument("--script", default="", help="the spoken script (semantic checks)")
    ap.add_argument("--strict", action="store_true", help="treat warnings as refusals")
    a = ap.parse_args()

    item: dict = {}
    if a.item:
        try:
            with open(a.item, encoding="utf-8") as fh:
                item = json.load(fh)
        except (OSError, ValueError) as exc:
            print(f"BLIND: cannot read {a.item}: {exc}")
            return 2
    title = a.title or item.get("title", "")
    desc = a.description or item.get("description", "")
    dur = a.duration_sec if a.duration_sec is not None else item.get("duration_sec")
    chan = a.channel or item.get("channel", "")
    if not title:
        print("BLIND: no title to check")
        return 2

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    owners = _owner_map(os.path.join(root, "content", "ch1_publish.json"),
                        os.path.join(root, "content", "ch2_publish.json"))
    problems = check(title, desc, dur, chan, owners, a.source or item.get("source", ""),
                     script=a.script or item.get("script", ""))
    for sev, rule, detail in problems:
        print(f"{sev.upper()} {rule}: {detail}")
    if refused(problems) or (a.strict and problems):
        print("REFUSED -- fix the text, do not upload it")
        return 3
    print("clean" + ("" if not problems else f" ({len(problems)} warning(s))"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
