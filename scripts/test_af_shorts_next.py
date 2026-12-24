#!/usr/bin/env python3
"""The 'next clip' selector must pick an unpublished clip that has a title -- and say so.

The failure this guards (2026-12-24): pcsev-short-af.yml could only be dispatched with a file
name, so rm04_s2 sat ready for nine days. A selector that silently picked an already-published
clip, or one with no title, would be worse than the manual rail it replaces.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import af_shorts_next as sel  # noqa: E402

fails = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


with tempfile.TemporaryDirectory() as tmp:
    pool = os.path.join(tmp, "af_shorts")
    os.makedirs(os.path.join(pool, "rm04"))
    for name, title in (("a_s0", "คลิปที่โพสต์แล้ว"), ("a_s1", "คลิปที่ยังไม่โพสต์"),
                        ("a_s2", None)):
        base = os.path.join(pool, "rm04", name)
        open(base + ".mp4", "wb").write(b"x")
        if title:
            open(base + ".title.txt", "w", encoding="utf-8").write(title)
    open(os.path.join(pool, "rm04", "a_s1.desc.txt"), "w", encoding="utf-8").write("คำอธิบาย")
    record = os.path.join(pool, "uploaded.json")
    json.dump({"uploads": [{"file": "content/af_shorts/rm04/a_s0.mp4"}]},
              open(record, "w", encoding="utf-8"))

    todo = sel.candidates(pool, record)
    check(len(todo) == 1, "an uploaded clip is skipped and a titleless clip is skipped")
    check(todo and todo[0]["title"] == "คลิปที่ยังไม่โพสต์", "the title is read from the .title.txt")
    check(todo and todo[0]["description"] == "คำอธิบาย", "the description is read when present")
    check(todo and todo[0]["file"].endswith("a_s1.mp4"), "the file path is what the upload needs")

    # nothing waiting is a WAIT (exit 3), not a failure and not a green "published"
    empty = os.path.join(tmp, "empty")
    os.makedirs(empty)
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = sel.main(["--pool", empty, "--record", os.path.join(empty, "none.json")])
    check(code == 3, "nothing waiting exits 3")
    check("nothing waiting" in buf.getvalue(), "nothing waiting says so out loud")

    buf = io.StringIO()
    with redirect_stdout(buf):
        code = sel.main(["--pool", pool, "--record", record])
    check(code == 0 and json.loads(buf.getvalue())["file"].endswith("a_s1.mp4"),
          "a waiting clip is printed as JSON on one line")

print()
if fails:
    print(f"FAILED ({len(fails)})")
    sys.exit(1)
print("PASS: the selector picks the next unpublished titled clip, or says nothing is waiting")
