"""An opening that promises nothing must fail; one that does must pass."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import opening_hook as oh  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def main() -> int:
    slow = {"narration": ["ในคืนที่เงียบงัน", "เสียงลมหายใจของเราดังขึ้น", "และความทรงจำก็หวนคืนมา"]}
    check(bool(oh.audit(slow)), "a poetic opening with no promise is refused")

    good = {"narration": ["คืนนี้ลองวางมือบนท้องแล้วหายใจเข้าลึก ๆ สามครั้ง",
                          "คุณจะรู้สึกว่าความรู้สึกผิดเบาลง",
                          "แล้วหลับได้โดยไม่ต้องตัดสินตัวเอง"]}
    check(oh.audit(good) == [], "an opening that promises tonight's result passes")

    thin = {"narration": ["ฟัง", "คืนนี้จะดีขึ้น"]}
    check(bool(oh.audit(thin)), "a one-word first line is refused")

    chapters = {"chapters": [{"narration": ["คืนนี้ทำได้เลย", "ง่ายมาก"[:4] + " และทำได้"]}]}
    check(oh.audit(chapters) == [], "chapters-style specs are read too")

    empty = {"narration": []}
    check(bool(oh.audit(empty)), "a spec with no narration is refused")

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)})")
        return 1
    print("PASS: the opening is judged, not assumed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
