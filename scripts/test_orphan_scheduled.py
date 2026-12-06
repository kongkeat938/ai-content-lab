"""A scheduled upload no manifest claims must be caught, and the check can fail."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import orphan_scheduled as osch  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def item(vid, privacy="private", publish_at=None, dur="PT24S"):
    return {"id": vid, "status": {"privacyStatus": privacy, "publishAt": publish_at},
            "contentDetails": {"duration": dur}, "snippet": {"title": vid}}


def main() -> int:
    recorded = {"ours1"}
    got = osch.orphans([item("stranger1", publish_at="2026-12-06T12:00:00Z"),
                        item("ours1", publish_at="2026-12-06T12:00:00Z"),
                        item("live1", privacy="public")], recorded)
    ids = [o["id"] for o in got]
    check(ids == ["stranger1"], f"only the unrecorded scheduled clip is flagged ({ids})")
    check(got[0]["publish_at"] == "2026-12-06T12:00:00Z", "the release time is reported")

    # The seven real ones measured on genx (2026-12-06) would all be flagged.
    real = [item(v, publish_at=f"2026-12-{d}T12:00:00Z")
            for v, d in (("4KI3yXWKOv8", "06"), ("GK5CCgc_VGU", "07"),
                         ("kvcpeHxQmpU", "08"), ("hZngaeQDCYo", "09"),
                         ("nbQCYLBn_Xo", "10"), ("nKCbG0JBmjk", "11"),
                         ("otQE_7rtZW8", "12"))]
    check(len(osch.orphans(real, set())) == 7, "all seven measured Shorts are caught")
    check(osch.orphans(real, {"4KI3yXWKOv8"})[0]["id"] != "4KI3yXWKOv8",
          "a recorded clip is not flagged")
    check(osch.orphans([], set()) == [], "a clean channel passes")

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)} failure(s))")
        return 1
    print("PASS: unrecorded scheduled uploads are detected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
