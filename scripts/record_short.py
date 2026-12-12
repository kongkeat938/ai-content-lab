#!/usr/bin/env python3
"""Record a published Short in content/<ch>_shorts.json from what YouTube says.

The rails write that ledger themselves, so a clip uploaded by hand is invisible to
brain_wake (measured 2026-12-12: both channels were called quiet for 52h while their
Shorts were live). This reads the video back from the API and files it, so the ledger
stays the single place that knows what went out -- and refuses a private or missing video.

    python3 scripts/record_short.py --channel ch2 --video yJQtHpXhz0Q
    python3 scripts/record_short.py --channel ch1 --video Lqs6pXr7Fxo --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKENS = {"ch1": "YT_CH1_REFRESH_TOKEN", "ch2": "YT_CH2_REFRESH_TOKEN",
          "ch3": "YT_CH3_REFRESH_TOKEN", "ch4": "YT_CH4_REFRESH_TOKEN"}


def access_token(env_key: str) -> str:
    refresh = os.environ.get(env_key)
    client_id, secret = os.environ.get("YT_CLIENT_ID"), os.environ.get("YT_CLIENT_SECRET")
    if not (refresh and client_id and secret):
        raise SystemExit(f"BLIND: {env_key}/YT_CLIENT_ID/YT_CLIENT_SECRET missing")
    body = urllib.parse.urlencode({
        "client_id": client_id, "client_secret": secret,
        "refresh_token": refresh, "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=body, timeout=60) as r:
        return json.load(r)["access_token"]


def read_video(token: str, video_id: str) -> dict:
    q = urllib.parse.urlencode({"part": "snippet,status,contentDetails", "id": video_id})
    req = urllib.request.Request(f"https://www.googleapis.com/youtube/v3/videos?{q}",
                                 headers={"Authorization": f"Bearer {token}"})
    items = json.load(urllib.request.urlopen(req, timeout=60)).get("items") or []
    if not items:
        raise SystemExit(f"BLIND: {video_id} is not visible to this account -- refusing to record it")
    item = items[0]
    if item["status"]["privacyStatus"] != "public":
        raise SystemExit(f"REFUSED: {video_id} is {item['status']['privacyStatus']}, not public")
    return item


def find_elsewhere(channel: str, video_id: str) -> str | None:
    """The manifest that already carries this id, if any.

    Measured 2026-12-12: a Short recorded here was already in <ch>_publish.json, and
    test_manifest_ids refuses an id that two manifests both count.
    """
    for name in (f"{channel}_publish.json", f"{channel}_shorts.json"):
        path = os.path.join(ROOT, "content", name)
        if not os.path.exists(path):
            continue
        blob = json.dumps(json.load(open(path, encoding="utf-8")))
        if video_id in blob:
            return name
    return None


def record(channel: str, video_id: str, path: str, item: dict) -> tuple[bool, str]:
    """Append unless already there; return (changed, message)."""
    data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"shorts": {}}
    shorts = data.setdefault("shorts", {})
    for entry in shorts.values():
        if entry.get("video_id") == video_id:
            return False, f"already recorded at {entry.get('posted_at')}"
    key = "%03d" % (len(shorts) + 1)
    snippet = item["snippet"]
    shorts[key] = {"video_id": video_id, "url": f"https://youtu.be/{video_id}",
                   "title": snippet["title"], "posted_at": snippet["publishedAt"]}
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(path, "a", encoding="utf-8").write("\n")
    return True, f"{channel} {key} {video_id} {snippet['publishedAt']}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True, choices=sorted(TOKENS))
    ap.add_argument("--video", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    item = read_video(access_token(TOKENS[args.channel]), args.video)
    path = os.path.join(ROOT, "content", f"{args.channel}_shorts.json")
    if args.dry_run:
        print("would record:", args.channel, args.video, item["snippet"]["publishedAt"])
        return 0
    elsewhere = find_elsewhere(args.channel, args.video)
    if elsewhere:
        print(f"no change: {args.video} is already in content/{elsewhere}")
        return 0
    changed, said = record(args.channel, args.video, path, item)
    print(("recorded: " if changed else "no change: ") + said)
    return 0 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
