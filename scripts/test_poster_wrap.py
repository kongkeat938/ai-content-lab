"""A poster title never breaks inside a Thai word.

Measured 2026-12-05 on the two videos scheduled for 2026-12-06: the cluster wrap
cut "ปล่อยวางความเครียด" into "ความเครี / ยดกังวล" and "หลับลึก" into "หลับ /
ลึก", so the cover that goes public read as a typo. The wrap now runs on
pythainlp word tokens; a word wider than the frame still falls back to clusters.
"""
from __future__ import annotations

import sys

sys.path.insert(0, "scripts")

from PIL import Image, ImageDraw  # noqa: E402

import make_poster as mp  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def lines_for(title: str) -> list[str]:
    return mp.text_layout(title, "", 0)["title_lines"]


def main() -> int:
    try:
        from pythainlp.tokenize import word_tokenize
    except Exception:  # noqa: BLE001
        print("SKIP: pythainlp is not installed, the word split cannot be judged")
        return 0

    cases = [
        "ธรรมะก่อนนอน 90 นาที หลับลึกถึงเช้า ปล่อยวางความเครียดทั้งวัน จิตสงบ · ฉบับที่ 5",
        "ข้อคิดชีวิต 90 นาที ฟังแล้วใจเบาลง ปล่อยวางความเหนื่อยล้า · ฉบับที่ 4",
        "ปล่อยวางความเครียดทั้งวันแล้วนอนหลับให้สนิท",
    ]
    for title in cases:
        lines = lines_for(title)
        joined = "".join(lines).replace(" ", "")
        check(joined == title.replace(" ", ""),
              f"every character survives the wrap: {title[:28]}…")
        words = [w for w in word_tokenize(title.replace(" ", "")) if w.strip()]
        cut = [w for w in words if len(w) > 1
               and any(ln.endswith(w[:len(w) - 1]) or ln.startswith(w[1:])
                       for ln in lines)]
        check(not cut, f"no word is cut in half ({title[:24]}…): {cut[:3]}")

    # A single word wider than the frame still has to break, and it may only
    # break between clusters.
    d = ImageDraw.Draw(Image.new("L", (10, 10)))
    f = mp.font("Kanit-Bold.ttf", 176)
    long_word = "ปล่อยวางความเครียดทั้งวันแล้วนอนหลับให้สนิท"
    seg = mp._cluster_lines(d, long_word, f, 900)
    check(len(seg) > 1, "a word too wide for the frame is split")
    check(not any(s.endswith(tuple(mp.LEADING_VOWELS)) for s in seg),
          f"no line ends on a leading vowel: {seg}")
    check(all(mp._starts_a_cluster(s) for s in seg),
          f"no line opens on a mark or a following vowel: {seg}")

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)} failure(s))")
        return 1
    print("PASS: poster titles wrap on words, and a long word breaks legally")
    return 0


if __name__ == "__main__":
    sys.exit(main())
