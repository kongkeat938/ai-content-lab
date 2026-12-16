#!/usr/bin/env python3
"""Drain content/unlist_queue.json, one video at a time, through the unlist owner.

`check_duplicates.py --unlist` is the only thing that may change a video's privacy, and it
costs 50 Data API units per video. So the queue is drained by a scheduled run that starts after
the 08:00 UTC quota reset, stops at the first failure (a 403 means every remaining call would
fail too), and leaves `done_at` in the file so a re-run never spends a unit twice.

    python3 scripts/unlist_queue.py --dry-run
    python3 scripts/unlist_queue.py
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUEUE = os.path.join(ROOT, "content", "unlist_queue.json")
MANIFEST = {"genx": "content/ch1_publish.json", "dharma": "content/ch2_publish.json",
            "kongkeat": "content/ch4_publish.json"}


def load(path: str = QUEUE) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, list):
        data = {"items": data}
    data.setdefault("items", [])
    return data


def save(data: dict, path: str = QUEUE) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)


def mark_manifest(item: dict, root: str = ROOT) -> bool:
    """Keep the manifest honest: an unlisted video is not 'published' any more."""
    path = os.path.join(root, MANIFEST.get(item.get("slug", ""), ""))
    if not os.path.exists(path):
        return False
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    entries = data if isinstance(data, list) else data.get("videos", [])
    for e in entries:
        if e.get("video_id") == item["video_id"]:
            e["state"] = "unlisted"
            e["unlisted_at"] = item.get("done_at")
            e["unlisted_reason"] = item.get("reason")
            if not isinstance(data, list):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, ensure_ascii=False, indent=1)
            return True
    return False


def drain(data: dict, run=subprocess.run, dry_run: bool = False) -> tuple[int, int]:
    """Unlist every pending item. Returns (done, failed). Stops at the first failure."""
    done = failed = 0
    for item in data["items"]:
        if item.get("done_at"):
            continue
        cmd = [sys.executable, os.path.join(ROOT, "scripts", "check_duplicates.py"),
               "--slug", item.get("slug", "dharma"), "--unlist", item["video_id"],
               "--reason", item.get("reason", "queued by AF")]
        if dry_run:
            print("would unlist", item.get("slug"), item["video_id"], item.get("title", "")[:40])
            continue
        rc = run(cmd, cwd=ROOT).returncode
        if rc != 0:
            item["last_error"] = f"exit {rc} at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}"
            failed += 1
            break
        item["done_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        item["manifest_updated"] = mark_manifest(item)
        done += 1
    return done, failed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", default=QUEUE)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = load(args.queue)
    pending = [i for i in data["items"] if not i.get("done_at")]
    print(f"{len(data['items'])} queued, {len(pending)} pending")
    done, failed = drain(data, dry_run=args.dry_run)
    if not args.dry_run:
        save(data, args.queue)
    print(f"done={done} failed={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
