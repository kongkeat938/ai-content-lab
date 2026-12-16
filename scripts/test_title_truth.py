#!/usr/bin/env python3
"""A title may not promise more minutes than the file has.

Measured 2026-12-16: ledgers carry "ธรรมะก่อนนอน 90 นาที" on files that were a
10-16 minute narration repeated 5-9 times; once the repeat was removed the same
titles would have promised 90 minutes on 12. This guard fails if the rewrite
stops working or starts inflating.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import title_truth  # noqa: E402


def main() -> int:
    failures = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok else '  ' + detail}")
        if not ok:
            failures.append(name)

    check("hms parses to minutes", title_truth.minutes_from_hms("01:32:58") == 92,
          f"{title_truth.minutes_from_hms('01:32:58')}")
    check("mm:ss parses to minutes", title_truth.minutes_from_hms("32:58") == 32,
          f"{title_truth.minutes_from_hms('32:58')}")
    check("garbage is unreadable", title_truth.minutes_from_hms("n/a") is None)
    check("empty is unreadable", title_truth.minutes_from_hms(None) is None)

    check("a 90 minute claim on a 12 minute file is rewritten",
          title_truth.align("ธรรมะก่อนนอน 90 นาที · หลับลึก", 12)
          == "ธรรมะก่อนนอน 12 นาที · หลับลึก",
          title_truth.align("ธรรมะก่อนนอน 90 นาที · หลับลึก", 12))
    check("minutes are floored, never rounded up",
          title_truth.align("หลับลึก 20 นาที", 17) == "หลับลึก 17 นาที",
          title_truth.align("หลับลึก 20 นาที", 17))
    check("a truthful claim is left untouched",
          title_truth.align("หลับลึก 12 นาที", 12) == "หลับลึก 12 นาที")
    check("a title without a claim is untouched",
          title_truth.align("หลับลึกถึงเช้า", 12) == "หลับลึกถึงเช้า")
    check("an unreadable duration leaves the title alone",
          title_truth.align("หลับลึก 90 นาที", None) == "หลับลึก 90 นาที")
    check("only the first claim is rewritten",
          title_truth.align("90 นาที ฟัง 90 นาที", 12) == "12 นาที ฟัง 90 นาที",
          title_truth.align("90 นาที ฟัง 90 นาที", 12))

    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        return 1
    print("\nOK: a title names the file's real length")
    return 0


if __name__ == "__main__":
    sys.exit(main())
