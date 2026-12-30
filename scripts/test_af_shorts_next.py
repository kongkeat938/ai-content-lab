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

    # A refusal must be remembered, or the same clip comes back forever. Measured 2026-12-29:
    # ten red pcsev-short-af runs on one clip.
    refused = os.path.join(pool, "refused.json")
    json.dump({"refused": [{"file": "content/af_shorts/rm04/a_s1.mp4",
                            "reason": "the reviewer saw a still picture"}]},
              open(refused, "w", encoding="utf-8"), ensure_ascii=False)
    check(sel.candidates(pool, record, refused=refused) == [],
          "a refused clip is not offered again")
    check(sel.main(["--pool", pool, "--record", record, "--refused", refused]) == 3,
          "a pool whose only clip was refused is 'nothing waiting' (exit 3), not a retry")

    # A Short cut from a render the gate held would publish the very thing the gate refused.
    deep = os.path.join(pool, "held_1")
    os.makedirs(deep)
    open(os.path.join(deep, "held_1_s0.mp4"), "wb").write(b"x")
    open(os.path.join(deep, "held_1_s0.title.txt"), "w", encoding="utf-8").write("ตัดจากคลิปที่ถูกกัก")
    manifest = os.path.join(tmp, "ch4_publish.json")
    json.dump({"videos": [{"key": "held_1", "state": "held_unwatched",
                           "title": "คลิปที่ถูกกัก"}]},
              open(manifest, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"refused": []}, open(refused, "w", encoding="utf-8"))
    left = sel.candidates(pool, record, manifest=manifest, refused=refused)
    check([c["file"].rsplit("/", 1)[-1] for c in left] == ["a_s1.mp4"],
          "a clip cut from a held render is skipped and the good clip behind it is offered")
    json.dump({"videos": [{"key": "held_1", "state": "published"}]},
              open(manifest, "w", encoding="utf-8"))
    left = sel.candidates(pool, record, manifest=manifest, refused=refused)
    check(len(left) == 2, "the same clip is offered once its parent render is published")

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
        code = sel.main(["--pool", pool, "--record", record, "--refused", refused,
                         "--manifest", manifest])
    check(code == 0 and json.loads(buf.getvalue())["file"].endswith("held_1_s0.mp4"),
          "a waiting clip is printed as JSON on one line")

    # K's rule: one live title, one video. Three near-identical cuts sharing a title is the
    # repetitive volume that measured 0 views (2026-12-05..14), so the selector offers one.
    for n in (1, 2):
        d = os.path.join(pool, f"dup_{n}")
        os.makedirs(d)
        base = os.path.join(d, f"dup_{n}_s0")
        open(base + ".mp4", "wb").write(b"x")
        open(base + ".title.txt", "w", encoding="utf-8").write("ภาพเดียวกันทั้งเรื่อง")
    same = [c for c in sel.candidates(pool, record, manifest=manifest, refused=refused)
            if c["title"] == "ภาพเดียวกันทั้งเรื่อง"]
    check(len(same) == 1, "two clips with the same title are offered once, not twice")

    # A refused STORY must not come back under a new file name. Measured 2026-12-30: three
    # builds of 'ป่าเดียวกันทั้งเรื่อง' shared one picture (first-frame md5 10c4aba4) and each
    # was refused for the same reason, and 'ยักษ์ที่ตัวใหญ่กว่าทุกคน' was built three times.
    # Before the fix the selector skipped only the refused FILE, so every rebuild of the same
    # story was offered again (issue #523, four rail fires on one story).
    d = os.path.join(pool, "retry_1")
    os.makedirs(d)
    base = os.path.join(d, "retry_1_s0")
    open(base + ".mp4", "wb").write(b"x")
    open(base + ".title.txt", "w", encoding="utf-8").write("เรื่องที่ถูกตีกลับ")
    json.dump({"refused": [{"file": "content/af_shorts/retry_1/retry_1_s0.mp4",
                            "reason": "picture does not match the story"}]},
              open(refused, "w", encoding="utf-8"), ensure_ascii=False)
    d2 = os.path.join(pool, "retry_2")
    os.makedirs(d2)
    base2 = os.path.join(d2, "retry_2_s0")
    open(base2 + ".mp4", "wb").write(b"x")
    open(base2 + ".title.txt", "w", encoding="utf-8").write("เรื่องที่ถูกตีกลับ")
    skipped = []
    left = sel.candidates(pool, record, manifest=manifest, refused=refused, skipped=skipped)
    check([c["file"].rsplit("/", 1)[-1] for c in left].count("retry_2_s0.mp4") == 0,
          "a rebuild of a refused story is not offered again")
    check(any("already refused" in s["why"] for s in skipped),
          "the selector says out loud that the story was refused")
    json.dump({"refused": []}, open(refused, "w", encoding="utf-8"))


print()
if fails:
    print(f"FAILED ({len(fails)})")
    sys.exit(1)
print("PASS: the selector picks the next unpublished titled clip, or says nothing is waiting")
