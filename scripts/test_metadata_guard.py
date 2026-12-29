#!/usr/bin/env python3
"""Each rule of metadata_guard must be able to FAIL, and the rail must carry no sales link."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import metadata_guard as G  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    if not ok:
        FAILS.append(what)
    print(f"{'ok  ' if ok else 'FAIL'} {what}")


def rules(found: list[tuple[str, str, str]]) -> list[str]:
    return [r for _sev, r, _d in found]


def main() -> int:
    owners = {"F4qFHoVpEyI": "dharma", "AbCdEfGhIjK": "genx", "ShaRedXXXXX": "dharma",
              "ShaRedXXXXX": "genx"}

    # 1. the sales link K found on both channel pages
    bad = G.check("ทดลองนอนตะแคงขวา", "ต้องการคลิปแนวนี้สำหรับช่องคุณ? ดูราคา → "
                  "https://kongkeat938.github.io/ai-content-lab/portfolio/", 40, "dharma")
    check(G.refused(bad) and "sales_link" in rules(bad), "a hire link is fatal")
    check(not G.refused(G.check("หลับลึกถึงเช้า", "ฟังยาว ๆ ทั้งคืนได้เลยครับ", 40, "dharma")),
          "a clean description passes")

    # 2. a genx Short pointing at a dharma long-form (K's F4qFHoVpEyI finding)
    bad = G.check("ตอนห้องประชุม", "ฟังเวอร์ชันเต็มได้ที่นี่ → https://youtu.be/F4qFHoVpEyI",
                  None, "genx", owners)
    check(G.refused(bad) and "cross_channel_link" in rules(bad),
          "a dharma video id inside a genx description is fatal")
    check(not G.refused(G.check("ตอนห้องประชุม", "ฟังเต็ม → https://youtu.be/AbCdEfGhIjK",
                                None, "genx", owners)),
          "the channel's own video id passes")

    # 3. a title cut mid-word ("...บนหน้าท้องของคุณในตอ" came from "ในตอนนี้")
    src = "ธรรมะก่อนนอน 12 นาที · วางมือเบาเบาลงบนหน้าท้องของคุณในตอนนี้ · หลับลึกถึงเช้า"
    bad = G.check(src[:len(src) - 22], "", None, "dharma", {}, source=src)
    check("truncated_thai" in rules(bad), "a title that is a mid-word slice of its source warns")
    check("truncated_thai" in rules(G.check("ทดลองนอนตะแคงขวา: ทำให้หลับช้", "", None, "dharma")),
          "a title ending on a Thai mark warns whether or not a source is supplied")
    check("truncated_thai" not in rules(G.check("ปล่อยวางคนที่ทำให้เราทุกข์ใจ ฟังก่อนหลับ",
                                                "", None, "dharma")),
          "a whole-word title does not warn")

    # 4. English slugs in the description
    bad = G.check("ธรรมะก่อนนอน", "บทที่ผ่านมา: open · body · breath · letgo", None, "dharma")
    check("english_slug" in rules(bad), "an 'open · body · breath' list warns")

    # 5. the minute in the title must match the file
    bad = G.check("ธรรมะก่อนนอน 90 นาที · หลับลึกถึงเช้า", "", 86 * 60, "dharma")
    check("minute_mismatch" in rules(bad), "90 min in the title against an 86-min file warns")
    check("minute_mismatch" not in rules(G.check("ธรรมะก่อนนอน 86 นาที", "", 86 * 60, "dharma")),
          "86 against 86 does not warn")

    # 6. the openers K heard on every Short
    for chan, phrase in (("genx", "คุณไม่ต้องรู้สึกผิดที่อยากอยู่คนเดียวเงียบๆ"),
                         ("dharma", "วางมือเบาๆ ลงบนหน้าท้อง แล้วสูดลมหายใจ")):
        check("banned_opener" in rules(G.check(phrase, "", None, chan)),
              f"{chan} refuses to open with '{phrase[:12]}...'")

    # 6b. a sleep channel must not promise the opposite of sleep (K's live example)
    bad = G.check("ทดลองนอนตะแคงขวา: ทำให้หลับช้าและตื่นดี", "", None, "dharma")
    check(G.refused(bad) and "sleep_anti_goal" in rules(bad),
          "dharma refuses 'หลับช้า' as a benefit")
    check(not G.refused(G.check("ทดลองนอนตะแคงขวา: ทำให้หลับเร็วและตื่นสดชื่น", "", None, "dharma")),
          "the corrected wording passes")
    check(not G.refused(G.check("ทำให้หลับช้า", "", None, "genx")),
          "the rule is dharma-only")

    # 7. the rail itself: the hire link must be gone from the description builder
    src_shorts = open(os.path.join(HERE, "publish_shorts.py"), encoding="utf-8").read()
    check("portfolio/" not in src_shorts,
          "publish_shorts.py no longer sells a service in a channel description")

    print(f"\n{'FAILED (' + str(len(FAILS)) + ' failure(s))' if FAILS else 'PASS: 18 checks'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
