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

# Measured 2026-12-19 on the live r199 description: the night sets name their pieces
# 01_open.txt .. 08_metta.txt and every piece opens with the same transition line, so
# the description shipped "open · body · breath · letgo ..." and then repeated the
# transition eight times. Labels must be Thai and never repeat.
for folder in ("content/night_auto_202651_r199", "content/ch1_auto_202651_g157",
               "content/night_01"):
    path = os.path.join(ROOT, folder)
    if not os.path.isdir(path):
        print(f"skip labels/{folder} (missing)")
        continue
    names = m.topic_names(path)
    check(f"labels/{folder} are all Thai", all(re.search(r"[\u0e00-\u0e7f]", n) for n in names))
    check(f"labels/{folder} never repeat", len(names) == len(set(names)))
    check(f"labels/{folder} carry no file slug",
          not any(re.fullmatch(r"[a-z][a-z_]*", n) for n in names))

tl = m.topics_line(os.path.join(ROOT, "content/ch4_solve_07"))
check("topics_line caps at 6 + remainder", tl.count(" · ") <= 6 and "และอีก" in tl)


# YouTube builds chapters only from lines that start with a timestamp. The numbered
# list this builder used to write was plain text: no chapters, no key moments.
for folder in ("content/af_longform/ramakien_05", "content/af_longform/ramakien_04"):
    path = os.path.join(ROOT, folder)
    if not os.path.isdir(os.path.join(path, "audio")):
        print(f"skip chapters/{folder} (no committed voice)")
        continue
    text = m.story_description("t", 17, path)
    stamped = [l for l in text.splitlines() if re.match(r"^\d{2}:\d{2} ", l)]
    check(f"chapters/{folder} are timestamped", len(stamped) >= 3)
    if stamped:
        check(f"chapters/{folder} start at 00:00", stamped[0].startswith("00:00 "))
        secs = [int(l[:2]) * 60 + int(l[3:5]) for l in stamped]
        check(f"chapters/{folder} strictly increase", secs == sorted(set(secs)))
        check(f"chapters/{folder} every gap is >= 10 s",
              all(b - a >= 10 for a, b in zip(secs, secs[1:])))

sys.exit(1 if fails else 0)
