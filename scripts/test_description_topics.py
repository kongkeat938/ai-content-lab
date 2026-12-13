#!/usr/bin/env python3
"""The published description must read Thai, not file slugs.

A description that lists `bread_stale_fridge · steam_burns_worse` is broken for a
Thai audience and unsearchable. This pins the fix: topics come from the piece's own
question, and a slug never reaches the description.
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location("m", os.path.join(HERE, "add_release_to_manifest.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


for builder, folder in (("knowledge_description", "content/ch4_solve_07"),
                        ("knowledge_description", "content/ch4_solve_06"),
                        ("description_for", "content/night_01")):
                        ):
    path = os.path.join(ROOT, folder)
    if not os.path.isdir(path):
        print(f"skip {builder}/{folder} (missing)")
        continue
    text = getattr(m, builder)("t", 12, path)
    line = [l for l in text.splitlines() if "ตอนในคลิปนี้" in l or "บทที่ผ่านมา" in l]
    check(f"{builder}/{folder} has a topics line", bool(line))
    if line:
        check(f"{builder}/{folder} has no file slug", not re.search(r"[a-z]+_[a-z]+", line[0]))
        check(f"{builder}/{folder} contains Thai", bool(re.search(r"[\u0e00-\u0e7f]{10,}", line[0])))

tl = m.topics_line(os.path.join(ROOT, "content/ch4_solve_07"))
check("topics_line caps at 6 + remainder", tl.count(" · ") <= 6 and "และอีก" in tl)

sys.exit(1 if fails else 0)
