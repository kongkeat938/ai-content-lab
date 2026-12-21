#!/usr/bin/env python3
"""Declare the Thai audio as Thai on every post that says otherwise.

Measured 2026-12-21 (`audit_posts.py`, 793 posts): **429 posts carry
`defaultAudioLanguage: en-US`** -- ch1 145, ch2 156, ch3 49, ch4 79 -- while every clip
is Thai speech. YouTube uses that field for language targeting, so a Thai clip declared
English is offered to the wrong audience. The uploaders set `th` now; this pays down the
history.

    python3 scripts/fix_language.py                 # report only (1 unit per 50 videos)
    python3 scripts/fix_language.py --apply --limit 20

Cost: `videos.update` is 50 units per clip, so the whole debt is ~21,450 units -- about
three days of the project's 10,000/day. `--limit` keeps the day's uploads funded.
`videos.update` REPLACES the whole `snippet`, so every field read is written back; the
ledger `content/language_fixes.json` is the proof of what was sent.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ai_label  # noqa: E402

LEDGER = os.path.join(ROOT, "content", "language_fixes.json")
WANT = "th"
WRITABLE = ("title", "description", "tags", "categoryId", "defaultLanguage",
            "defaultAudioLanguage")


def load_ledger() -> dict:
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER, encoding="utf-8"))
    return {"fixed": {}}


def save_ledger(doc: dict) -> None:
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    json.dump(doc, open(LEDGER, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def needs_fix(snippet: dict) -> bool:
    return (snippet.get("defaultAudioLanguage") != WANT
            or snippet.get("defaultLanguage") not in (None, WANT))


def body(snippet: dict) -> dict:
    """The snippet to write back: everything we may write, language forced to Thai."""
    out = {k: snippet[k] for k in WRITABLE if snippet.get(k) is not None}
    out["defaultLanguage"] = WANT
    out["defaultAudioLanguage"] = WANT
    return out


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description="set defaultAudioLanguage=th")
    ap.add_argument("--channel", default="all")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=20)
    a = ap.parse_args(argv)

    doc = load_ledger()
    wanted = None if a.channel == "all" else a.channel
    todo, done = [], 0
    for slug, env, refresh in ai_label.channels():
        if wanted and slug != wanted:
            continue
        yt = ai_label.service(refresh)
        _, ids = ai_label.uploads(yt)
        ids = [i for i in ids if i not in doc["fixed"]]
        for i in range(0, len(ids), 50):
            res = ai_label.call(yt.videos().list(part="snippet",
                                                id=",".join(ids[i:i + 50])))
            for v in res.get("items", []):
                if needs_fix(v["snippet"]):
                    todo.append((slug, yt, v["id"], v["snippet"]))
        print(f"{slug}: {sum(1 for t in todo if t[0] == slug)} posts need th")

    print(f"total to fix: {len(todo)}")
    if not a.apply:
        for slug, _, vid, sn in todo[:15]:
            print(f"  {slug} {vid} audio={sn.get('defaultAudioLanguage')!r} "
                  f"lang={sn.get('defaultLanguage')!r} {sn['title'][:40]}")
        return 0
    for slug, yt, vid, sn in todo[: a.limit]:
        res = ai_label.call(yt.videos().update(part="snippet",
                                              body={"id": vid, "snippet": body(sn)}))
        got = res["snippet"]
        if got.get("defaultAudioLanguage") != WANT:
            print(f"FAIL {vid}: wrote th, read back {got.get('defaultAudioLanguage')!r}")
            return 1
        doc["fixed"][vid] = {"at": datetime.now(timezone.utc).isoformat(),
                             "channel": slug, "from": sn.get("defaultAudioLanguage")}
        save_ledger(doc)
        done += 1
    print(f"wrote {done} of {min(len(todo), a.limit)} planned; ledger {len(doc['fixed'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
