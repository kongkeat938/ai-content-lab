#!/usr/bin/env python3
"""A chapter card must never show a file slug.

Measured 2026-12-27: the vision reviewer refused `ch1_auto_202652_g169` twice --
"มีข้อความ Debug หลุดมาซ้อนทับบนหน้าจอ เช่นคำว่า '02 body', '04 letgo',
'06 gratitude'". Those were `label_for()` returning the piece stem with underscores
swapped for spaces, plus an index drawn next to it. A slug is not a label, and with
no Thai text to draw the card must draw nothing.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_chapter_video as MCV  # noqa: E402


def main() -> int:
    bad = []
    # No content dir -> nothing drawn (never the slug).
    for name in ("02_body", "04_letgo", "06_gratitude"):
        got = MCV.label_for(name)
        if got:
            bad.append(f"{name}: drew {got!r} with no Thai source -- a slug is not a label")

    tmp = tempfile.mkdtemp(prefix="chaplab_")
    with open(os.path.join(tmp, "02_body.txt"), "w", encoding="utf-8") as fh:
        fh.write("คืนนี้ลองวางมือลงบนท้อง แล้วหายใจเข้าลึก ๆ ช้า ๆ\nแล้วปล่อยออกยาว ๆ\n")
    got = MCV.label_for("02_body", tmp)
    if not MCV.THAI.search(got):
        bad.append(f"Thai piece gave a non-Thai label: {got!r}")
    if "_" in got or len(got) > 44:
        bad.append(f"label is a slug or too long for one line: {got!r}")
    if "02" in got:
        bad.append(f"label carries the piece number (reads as debug): {got!r}")

    # An English-only piece is drawn as nothing, not as English.
    with open(os.path.join(tmp, "03_other.txt"), "w", encoding="utf-8") as fh:
        fh.write("this piece has no thai at all\n")
    if MCV.label_for("03_other", tmp):
        bad.append("an English-only piece produced a label")

    if MCV.label_for("09_missing", tmp):
        bad.append("a missing piece produced a label")

    for b in bad:
        print("FAIL:", b)
    print("FAILED" if bad else "PASSED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
