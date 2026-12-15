#!/usr/bin/env python3
"""Push each published entry's manifest thumbnail to YouTube.

set_thumbnails.py reads a different manifest (man["thumbnails"], one dict for ch2), so it
cannot serve ch4_publish.json — that mismatch failed the first covers run (2026-12-15).
This one walks the entries themselves, so the file publish_batch would have used at upload
time is the file that gets set now.

    python3 scripts/push_covers.py --dry-run
    python3 scripts/push_covers.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import publish_batch as pb  # noqa: E402

MANIFEST = os.path.join(ROOT, "content/ch4_publish.json")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=MANIFEST)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    with open(args.manifest, encoding="utf-8") as fh:
        man = json.load(fh)
    todo = [v for v in man.get("videos", [])
            if v.get("state") == "published" and v.get("video_id") and v.get("thumbnail")
            and not v.get("thumbnail_set")]
    if not todo:
        print("every published entry already serves its manifest thumbnail")
        return 0
    for v in todo:
        path = v["thumbnail"] if os.path.isabs(v["thumbnail"]) else os.path.join(ROOT, v["thumbnail"])
        print(f"  {v['key']} -> {v['video_id']}  {v['thumbnail']}"
              f"{'' if os.path.exists(path) else '  (MISSING)'}")
    if args.dry_run:
        return 0

    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from google.oauth2.credentials import Credentials

    slug = man["channel_slug"]
    token = pb.access_token(slug)
    env = pb.TOKEN_ENV.get(slug, f"YT_{slug.upper().replace('-', '_')}_REFRESH_TOKEN")
    creds = Credentials(token=token, refresh_token=os.environ[env],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"],
                        client_secret=os.environ["YT_CLIENT_SECRET"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

    rc = 0
    for v in todo:
        path = v["thumbnail"] if os.path.isabs(v["thumbnail"]) else os.path.join(ROOT, v["thumbnail"])
        if not os.path.exists(path):
            print(f"  {v['key']}: no file, skipped", file=sys.stderr)
            rc = 1
            continue
        done = False
        for attempt in range(3):
            try:
                yt.thumbnails().set(videoId=v["video_id"],
                                    media_body=MediaFileUpload(path)).execute()
                done = True
                break
            except Exception as exc:  # noqa: BLE001
                text = str(exc)
                limited = "429" in text or "quotaExceeded" in text
                if limited and attempt < 2:
                    # Measured 2026-12-15: a burst of sets is throttled. Back off rather
                    # than lose the rest of the queue to one 429.
                    time.sleep(25 * (attempt + 1))
                    continue
                if limited:
                    print(f"  {v['key']}: deferred, the next run continues", file=sys.stderr)
                    done = None
                    break
                print(f"  {v['key']}: failed ({text[:200]})", file=sys.stderr)
                rc = 1
                break
        if done is None:
            break
        if not done:
            continue
        v["thumbnail_set"] = True
        print(f"  {v['key']}: set")
        time.sleep(6)

    with open(args.manifest, "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=1)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
