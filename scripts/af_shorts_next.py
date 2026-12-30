#!/usr/bin/env python3
"""The next Short AF has not published yet -- so the rail needs no input.

PCSEV is AF's channel (content/OWNERS.json, K 2026-12-01) and the agent's Shorts matrix may
not touch it. That left pcsev-short-af.yml dispatch-only: somebody had to name a file, and on
2026-12-24 the third rm04 clip had been sitting ready since 12-15 because nobody did.

    python3 scripts/af_shorts_next.py        # {"file":..., "title":..., "description":...}
    python3 scripts/af_shorts_next.py --list # every clip, oldest path first, with why it waits

Exit 3 = nothing waiting, which is a wait, not a failure. A clip needs a .title.txt next to
it: a Short published with a guessed title is worse than one that waits.

A clip is skipped, not retried, when the gate already said no about it:
  * its parent render is held/blocked in content/ch4_publish.json (a Short cut from a render
    the gate refused would publish the very thing the gate refused), or
  * af_upload recorded a refusal in refused.json.
Measured 2026-12-29: pcsev-short-af went red ten times in a row on the SAME clip
(pcsev_52091438797_s0, cut from a long-form held for "audio stops at 7 kHz"), because a
refusal recorded nothing and the selector handed back the oldest path every run -- one bad
clip at the head of the queue blocked every good clip behind it.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
POOL = os.path.join(ROOT, "content", "af_shorts")
RECORD = os.path.join(POOL, "uploaded.json")
REFUSED = os.path.join(POOL, "refused.json")
MANIFEST = os.path.join(ROOT, "content", "ch4_publish.json")
HELD_STATES = ("held", "held_unwatched", "blocked")


def published_files(record: str = RECORD) -> set[str]:
    """Basenames already recorded as uploaded, any channel."""
    if not os.path.exists(record):
        return set()
    d = json.load(open(record, encoding="utf-8"))
    rows = d.get("uploads") if isinstance(d, dict) else d
    out = set()
    for r in rows or []:
        f = (r or {}).get("file") or ""
        if f:
            out.add(os.path.basename(f))
    return out


def refused_files(refused: str = REFUSED) -> dict[str, str]:
    """Basename -> the reason the gate refused it, from the refusal ledger."""
    if not os.path.exists(refused):
        return {}
    d = json.load(open(refused, encoding="utf-8"))
    rows = d.get("refused") if isinstance(d, dict) else d
    return {os.path.basename((r or {}).get("file") or ""): (r or {}).get("reason") or "refused"
            for r in rows or [] if (r or {}).get("file")}


def held_renders(manifest: str = MANIFEST) -> dict[str, str]:
    """Manifest key -> state, for the rows the gate refused. A pool dir is named after the key."""
    if not os.path.exists(manifest):
        return {}
    d = json.load(open(manifest, encoding="utf-8"))
    rows = d.get("videos") if isinstance(d, dict) else d
    return {(r or {}).get("key"): (r or {}).get("state") for r in rows or []
            if (r or {}).get("key") and (r or {}).get("state") in HELD_STATES}


def why_skip(path: str, pool: str, refused: dict[str, str],
             held: dict[str, str]) -> str:
    """'' when the clip may publish, else the measured reason it may not."""
    base = os.path.basename(path)
    if base in refused:
        return "refused: " + refused[base]
    parts = os.path.relpath(path, pool).split(os.sep)
    if len(parts) > 1 and parts[0] in held:
        return f"parent render {parts[0]} is {held[parts[0]]} -- do not publish what the gate refused"
    return ""


def _norm_title(text: str) -> str:
    return re.sub(r"[^0-9a-zก-๙]+", "", (text or "").lower().replace("#shorts", ""))


def refused_titles(no: dict[str, str], pool: str = POOL) -> dict[str, str]:
    """Normalised title -> refusal reason, for stories the gate already said no about.

    A refused story must not come back under a new file name. Measured 2026-12-30: three
    builds of 'ป่าเดียวกันทั้งเรื่อง' (52115947383, 52129857272, 52209388987) carried one
    picture (first-frame md5 10c4aba4) and each was refused for the same reason, and
    'ยักษ์ที่ตัวใหญ่กว่าทุกคน' was built three times -- four rail fires spent on one story
    (issue #523). The gate was right; the picker kept handing the story back.
    """
    out: dict[str, str] = {}
    for path in glob.glob(os.path.join(pool, "**", "*.mp4"), recursive=True):
        if os.path.basename(path) not in no:
            continue
        tpath = os.path.splitext(path)[0] + ".title.txt"
        if os.path.exists(tpath):
            title = _norm_title(open(tpath, encoding="utf-8").read())
            if title:
                out[title] = no[os.path.basename(path)]
    return out


def live_short_titles(record: str = RECORD) -> set[str]:
    """Titles the Shorts record already published -- ห้ามซ้ำ starts with our own bookkeeping."""
    if not os.path.exists(record):
        return set()
    d = json.load(open(record, encoding="utf-8"))
    rows = d.get("uploads") if isinstance(d, dict) else d
    return {_norm_title((r or {}).get("title")) for r in rows or [] if (r or {}).get("title")}


def candidates(pool: str = POOL, record: str = RECORD, manifest: str = MANIFEST,
               refused: str = REFUSED, skipped: list | None = None) -> list[dict]:
    """Every clip with a title that is neither published nor refused, oldest path first.

    One title is offered once: three near-identical cuts sharing a title is the repetitive
    volume that measured 0 views on 2026-12-05..14, and K's rule is one live title, one video.
    """
    done = published_files(record)
    no = refused_files(refused)
    held = held_renders(manifest)
    titles = live_short_titles(record)
    said_no = refused_titles(no, pool)
    out = []
    for path in sorted(glob.glob(os.path.join(pool, "**", "*.mp4"), recursive=True)):
        if os.path.basename(path) in done:
            continue
        tpath = os.path.splitext(path)[0] + ".title.txt"
        if not os.path.exists(tpath):
            if skipped is not None:
                skipped.append({"file": os.path.relpath(path, ROOT), "why": "no .title.txt"})
            continue
        title = open(tpath, encoding="utf-8").read().strip()
        if not title:
            if skipped is not None:
                skipped.append({"file": os.path.relpath(path, ROOT), "why": "empty .title.txt"})
            continue
        why = why_skip(path, pool, no, held)
        if why:
            if skipped is not None:
                skipped.append({"file": os.path.relpath(path, ROOT), "why": why})
            continue
        key = _norm_title(title)
        if key in said_no:
            if skipped is not None:
                skipped.append({"file": os.path.relpath(path, ROOT),
                                "why": f"title already refused -- do not rebuild the same story: "
                                       f"{said_no[key]}"})
            continue
        if key in titles:
            if skipped is not None:
                skipped.append({"file": os.path.relpath(path, ROOT),
                                "why": f"duplicate title {title!r} -- one live title, one video"})
            continue
        titles.add(key)
        dpath = os.path.splitext(path)[0] + ".desc.txt"
        desc = open(dpath, encoding="utf-8").read().strip() if os.path.exists(dpath) else ""
        out.append({"file": os.path.relpath(path, ROOT), "title": title,
                    "description": desc, "bytes": os.path.getsize(path)})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--pool", default=POOL)
    ap.add_argument("--record", default=RECORD)
    ap.add_argument("--refused", default=REFUSED)
    ap.add_argument("--manifest", default=MANIFEST)
    a = ap.parse_args(argv)
    skipped: list = []
    todo = candidates(a.pool, a.record, a.manifest, a.refused, skipped)
    if a.list:
        for c in todo:
            print(f"{c['file']}\t{c['bytes']}\t{c['title'][:60]}")
        for s in skipped:
            print(f"SKIP {s['file']}\t{s['why']}")
        return 0
    if not todo:
        print("nothing waiting: every clip in content/af_shorts/ is published, refused "
              "or cut from a render the gate held")
        return 3
    print(json.dumps(todo[0], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
