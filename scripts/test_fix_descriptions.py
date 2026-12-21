#!/usr/bin/env python3
"""The disclosure inserter must never lose text, duplicate itself, or touch a post twice."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fix_descriptions as fd

DESC = "หัวเรื่อง\n\nเล่าเรื่องจากจิตรกรรมฝาผนังไทย 20 นาที\n\n00:00 เริ่ม\n\nฝากกดติดตามช่อง PCSEV\n\n— ช่องพี่น้อง —\nFarmmer"


def main() -> int:
    fails = 0

    def check(name, ok):
        nonlocal fails
        print(("ok   " if ok else "FAIL ") + name)
        fails += 0 if ok else 1

    out = fd.fixed(DESC)
    check("the disclosure lands in the description", fd.MARKER in out)
    check("the disclosure text is the agreed sentence", fd.DISCLOSURE in out)
    check("nothing before the anchor is lost", out.startswith(DESC.split("ฝากกดติดตามช่อง")[0]))
    check("the anchor survives", "ฝากกดติดตามช่อง PCSEV" in out)
    check("the insert is before the subscribe line",
          out.index(fd.MARKER) < out.index("ฝากกดติดตามช่อง"))
    check("applying twice changes nothing", fd.fixed(out) == out)
    check("one disclosure only", out.count(fd.DISCLOSURE) == 1)

    no_anchor = "เรื่องเล่า ไม่มีบรรทัดติดตาม"
    tail = fd.fixed(no_anchor)
    check("a description with no anchor still gets the line", fd.MARKER in tail)
    check("and keeps its own text first", tail.startswith(no_anchor))

    sibling = "เนื้อหา\n\n— ช่องพี่น้อง —\nFarmmer"
    sib = fd.fixed(sibling)
    check("the sibling-channel anchor is used when the subscribe line is gone",
          sib.index(fd.MARKER) < sib.index("— ช่องพี่น้อง —"))

    entries = fd.manifest()
    check(f"the manifest yields posts to fix ({len(entries)})", len(entries) >= 1)
    check("every manifest post carries a video id", all(e.get("video_id") for e in entries))
    check("only published/unlisted entries are touched",
          {e["state"] for e in entries} <= {"published", "unlisted"})

    print(f"\n{'FAILED' if fails else 'PASSED'} ({fails} failures)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
