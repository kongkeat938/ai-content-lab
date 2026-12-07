"""Two titles must not come out looking like the same cover."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import make_poster as mp  # noqa: E402

TITLES = [
    "ความรู้สึกผิดที่แบกมานาน", "นอนไม่หลับ ใจไม่สงบ", "ความเหงาในวันที่คนอื่นมีคู่",
    "กลัวอนาคตจนอยู่กับปัจจุบันไม่ได้", "คนที่ทำให้เราเหนื่อยแต่เราปล่อยไม่ได้",
    "คุณค่าที่ไม่ต้องพิสูจน์", "คืนที่ใจเบาลง", "คำว่าไม่ที่เราพูดไม่ได้",
    "พ่อแม่ที่รักเราไม่เท่ากัน", "ความกลัวการถูกทอดทิ้ง", "วันหยุดที่รู้สึกผิด",
    "คืนนี้วางลงได้",
]
FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def main() -> int:
    variants = [mp.variant_for(t) for t in TITLES]
    accents = {a for _, a in variants}
    layouts = {l for l, _ in variants}
    check(len(accents) >= 4, f"at least 4 accents across 12 titles ({len(accents)})")
    check(len(layouts) >= 3, f"at least 3 layouts across 12 titles ({len(layouts)})")
    check(mp.variant_for(TITLES[0]) == variants[0], "the same title always gets the same cover")

    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "src.png")
    Image.new("RGB", (1920, 1080), (40, 46, 58)).save(src)
    digests = []
    for i, title in enumerate(TITLES[:4]):
        out = os.path.join(tmp, f"{i}.png")
        mp.build(src, out, title, "เรื่องเล่าก่อนนอน", -1, scale=0.25)
        digests.append(hashlib.md5(open(out, "rb").read()).hexdigest())
    check(len(set(digests)) == 4, "four titles render four different covers")
    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)})")
        return 1
    print("PASS: covers vary with the title")
    return 0


if __name__ == "__main__":
    sys.exit(main())
