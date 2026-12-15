#!/usr/bin/env python3
"""One title = one video: two content sets must not share a title.

Measured 2026-12-15 on the live channel: five dharma long-forms carried
"ธรรมะก่อนนอน 90 นาที หลับลึกถึงเช้า ปล่อยวางความเครียดทั้งวัน จิตสงบ · ฉบับที่ N",
76 of 80 characters identical, and reach fell with each one (186 views for the
first, 9 for the newest). The edition number was the only difference, so YouTube
and a viewer both saw one title. The title's middle now comes from the set itself.

This guard fails if a title can be built from a constant again.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import add_release_to_manifest as M  # noqa: E402

fails = []


def check(name, got, want):
    if got != want:
        fails.append(f"{name}: got {got!r}, want {want!r}")


def _set(tmp: str, name: str, first: str) -> str:
    d = os.path.join(tmp, name)
    os.makedirs(d)
    with open(os.path.join(d, "01_open.txt"), "w", encoding="utf-8") as fh:
        fh.write(first + "\n\nบรรทัดถัดไปของบท\n")
    with open(os.path.join(d, "02_body.txt"), "w", encoding="utf-8") as fh:
        fh.write("บทอื่น\n")
    return d


def shared_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        a = _set(tmp, "a", "ดึงลมหายใจเข้าลึกที่สุดในตอนนี้")
        b = _set(tmp, "b", "นอนไม่หลับใช่ไหม คืนนี้ลองวางมือบนท้อง")
        empty = os.path.join(tmp, "empty")
        os.makedirs(empty)

        ta = M.distinct_title("dharma", 90, a)
        tb = M.distinct_title("dharma", 90, b)
        check("a differs from b", ta != tb, True)
        # The difference must appear early: sharing the brand + length is fine, sharing
        # the whole sentence is the bug that shipped five identical titles.
        prefix = shared_prefix(ta, tb)
        if prefix > 30:
            fails.append(f"titles share {prefix} characters before they differ: {ta!r} vs {tb!r}")
        if len(ta) > M.TITLE_MAX or len(tb) > M.TITLE_MAX:
            fails.append(f"title over {M.TITLE_MAX} chars: {len(ta)}/{len(tb)}")
        if "ฉบับที่" in ta:
            fails.append(f"a first upload should not need an edition number: {ta!r}")

        # The hook really is the set's own line, not a constant.
        if "ดึงลมหายใจเข้าลึก" not in ta:
            fails.append(f"the set's opening line is missing from {ta!r}")
        if "นอนไม่หลับ" not in tb:
            fails.append(f"the second set's hook is missing from {tb!r}")

        # A set with nothing readable must still produce a publishable title.
        fallback = M.distinct_title("dharma", 90, empty)
        if not fallback or len(fallback) > M.TITLE_MAX:
            fails.append(f"no usable fallback title: {fallback!r}")
        check("fallback keeps the brand", fallback.startswith("ธรรมะก่อนนอน 90 นาที"), True)

        # A build that started before the fix still passes the old default sentence:
        # recognising it is what gives that build its own hook without a re-render.
        old_dharma = "ธรรมะก่อนนอน 90 นาที หลับลึกถึงเช้า ปล่อยวางความเครียดทั้งวัน จิตสงบ · ฉบับที่ 9"
        check("the rail default is recognised", M.is_generic_title("dharma", old_dharma), True)
        check("a real title is not", M.is_generic_title("dharma", ta), False)
        check("another channel's default is not",
              M.is_generic_title("genx", old_dharma), False)

        # A set is numbered files; anything else is not a set. Passed the repo root,
        # theme_from_content once returned the first line of requirements.txt.
        check("the repo root is not a set", M.theme_from_content(M.ROOT), "")
        check("a real set yields a hook", bool(M.theme_from_content(a)), True)
        check("an empty dir is not a set", M.theme_from_content(empty), "")

        # genx must not borrow dharma's brand.
        tg = M.distinct_title("genx", 90, a)
        if not tg.startswith("ข้อคิดชีวิต 90 นาที"):
            fails.append(f"genx title lost its brand: {tg!r}")

    for f in fails:
        print("FAIL", f)
    # A blocked entry never reaches YouTube, so it must not take a title. Measured
    # 2026-12-15: one refused sibling made the ramakien_05 rebuild queue as "ฉบับที่ 9".
    t = "รามเกียรติ์: กวางทองตัวเดียวที่จุดสงครามทั้งเรื่อง"
    check("blocked sibling does not steal the title",
          M.unique_title(t, [{"title": t, "state": "blocked"},
                             {"title": "x · ฉบับที่ 2", "state": "published"}]), t)
    check("a live duplicate still gets a number",
          M.unique_title(t, [{"title": t, "state": "published"}]), t + " · ฉบับที่ 2")
    check("the cover never prints an edition number",
          M.cover_line(t + " · ฉบับที่ 9"), M.cover_line(t))
    print("OK test_distinct_titles" if not fails else "FAILED test_distinct_titles")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
