#!/usr/bin/env python3
"""Put the synthetic-voice disclosure into descriptions that were written before it existed.

Measured 2026-12-21: the disclosure line landed in `add_release_to_manifest.py` at
23:42Z on 2026-12-20, but six videos had already been published (the newest at 16:28Z),
so every live post predates it. A post that says nothing about its synthetic narration
is the thing K asked to stop.

    python3 scripts/fix_descriptions.py                  # plan
    python3 scripts/fix_descriptions.py --apply --limit 10
    python3 scripts/fix_descriptions.py --apply --channel ch4

videos.update(part="snippet") costs 50 units, so a 403 quotaExceeded is reported as
deferred (exit 3) and the next run resumes from content/description_fixes.json.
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

LEDGER = os.path.join(ROOT, "content", "description_fixes.json")
ENV = {"ch4": "YT_CH4_REFRESH_TOKEN"}
DISCLOSURE = ("เสียงบรรยายสร้างด้วยระบบสังเคราะห์เสียง (TTS) — ภาพทุกภาพเป็นภาพเขียนจริงบนผนัง "
              "ไม่ได้สร้างขึ้นด้วย AI")
MARKER = "สังเคราะห์เสียง"


def manifest() -> list:
    path = os.path.join(ROOT, "content", "ch4_publish.json")
    doc = json.load(open(path, encoding="utf-8"))
    items = doc if isinstance(doc, list) else (doc.get("videos") or doc.get("entries") or [])
    return [e for e in items if e.get("video_id") and e.get("state") in ("published", "unlisted")]


def fixed(desc: str) -> str:
    if MARKER in desc:
        return desc
    for anchor in ("ฝากกดติดตามช่อง", "— ช่องพี่น้อง —"):
        if anchor in desc:
            return desc.replace(anchor, DISCLOSURE + "\n" + anchor, 1)
    return desc + "\n\n" + DISCLOSURE


def load_ledger() -> dict:
    if os.path.exists(LEDGER):
        return json.load(open(LEDGER, encoding="utf-8"))
    return {"fixed": {}}


def save_ledger(doc: dict) -> None:
    with open(LEDGER, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1, sort_keys=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="ch4", choices=sorted(ENV))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=10)
    a = ap.parse_args()

    entries = manifest()
    entries.sort(key=lambda e: e["state"] != "published")  # live posts first
    yt = ai_label.service(os.environ[ENV[a.channel]]) if a.apply else None
    todo = [e for e in entries if MARKER not in e.get("description", "")]
    print(f"{len(entries)} manifest posts, {len(todo)} without the disclosure")
    if not a.apply:
        for e in todo:
            print(f"  would fix {e['video_id']} {e['state']:9} {e['title'][:50]}")
        return 0

    led = load_ledger()
    written = 0
    live = {}
    for i in range(0, len(todo), 50):
        chunk = [e["video_id"] for e in todo[i:i + 50]]
        got = yt.videos().list(part="snippet", id=",".join(chunk), maxResults="50").execute()
        live.update({v["id"]: v["snippet"] for v in got.get("items", [])})
    for e in todo:
        vid = e["video_id"]
        if vid in led["fixed"]:
            continue
        if written >= a.limit:
            break
        sn = live.get(vid)
        if not sn:
            print(f"  {vid}: not on the channel, skipped")
            continue
        if MARKER in sn.get("description", ""):
            led["fixed"][vid] = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                 "state": e["state"], "note": "already live"}
            save_ledger(led)
            continue
        body = {"id": vid, "snippet": {
            "title": sn["title"],
            "description": fixed(sn.get("description", "")),
            "tags": sn.get("tags") or [],
            "categoryId": sn.get("categoryId") or "24",
        }}
        try:
            echo = yt.videos().update(part="snippet", body=body).execute()
        except Exception as exc:  # noqa: BLE001 - the quota branch is the point
            if ai_label.is_quota_error(exc):
                print(f"quota exhausted after {written}; deferred to the next run")
                save_ledger(led)
                return 3
            print(f"  {vid}: {exc}")
            continue
        got = (echo.get("snippet") or {}).get("description", "")
        if MARKER not in got:
            print(f"  {vid}: write did not echo the disclosure")
            continue
        led["fixed"][vid] = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "state": e["state"]}
        save_ledger(led)
        written += 1
        print(f"  fixed {vid} ({e['state']})")
    print(f"fixed {written} now ({len(led['fixed'])} total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
