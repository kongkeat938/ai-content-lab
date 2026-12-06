#!/usr/bin/env python3
"""Uploads that will go public on YouTube's clock but no manifest records.

Measured 2026-12-06 on genx: seven Shorts sat `private` with `publishAt` from
12-06 to 12-12, every one 1080x1920 and 20-26 s, and none of them appeared in any
`content/*.json`. Nothing in this repo made them (both publishers call
`verify_short`, which refuses 1080x1920), so an outside auto-poster was filling the
channel's slots with clips below K's bar -- and no rail would ever have seen it.

Anything below the standard must not go live ("ถ้าไม่ได้มาตรฐานห้ามอัพเลย"), and a
scheduled release fires without us, so the check has to run on the live channel,
not on the manifests.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def recorded_ids(patterns=None) -> set:
    """Every video id any manifest records."""
    ids = set()
    for path in (patterns or [os.path.join(ROOT, "content", "*.json")]):
        for f in glob.glob(path):
            try:
                data = json.load(open(f, encoding="utf-8"))
            except (OSError, ValueError):
                continue
            stack = [data]
            while stack:
                cur = stack.pop()
                if isinstance(cur, dict):
                    if cur.get("video_id"):
                        ids.add(cur["video_id"])
                    stack.extend(cur.values())
                elif isinstance(cur, list):
                    stack.extend(cur)
    return ids


def orphans(items, recorded: set) -> list:
    """Videos YouTube will publish on its own that no manifest claims."""
    out = []
    for it in items:
        st = it.get("status", {})
        if st.get("privacyStatus") == "public":
            continue
        # Only a publishAt fires without us; unlisted/parked clips cannot.
        if st.get("publishAt") and it.get("id") not in recorded:
                out.append({"id": it.get("id"),
                            "privacy": st.get("privacyStatus"),
                            "publish_at": st.get("publishAt"),
                            "duration": it.get("contentDetails", {}).get("duration"),
                            "title": (it.get("snippet", {}).get("title") or "")[:60]})
    return out


def fetch(token_env: str) -> list:
    import urllib.parse
    import urllib.request

    def token() -> str:
        body = urllib.parse.urlencode({
            "client_id": os.environ["YT_CLIENT_ID"],
            "client_secret": os.environ["YT_CLIENT_SECRET"],
            "refresh_token": os.environ[token_env],
            "grant_type": "refresh_token"}).encode()
        return json.loads(urllib.request.urlopen(
            "https://oauth2.googleapis.com/token", data=body, timeout=30).read())["access_token"]

    def get(url: str, tok: str) -> dict:
        return json.loads(urllib.request.urlopen(
            urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"}),
            timeout=60).read())

    tok = token()
    uploads = get("https://www.googleapis.com/youtube/v3/channels?part=contentDetails"
                  "&mine=true", tok)["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = [], None
    while True:
        url = (f"https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails"
               f"&playlistId={uploads}&maxResults=50" + (f"&pageToken={page}" if page else ""))
        r = get(url, tok)
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        page = r.get("nextPageToken")
        if not page or len(ids) >= 400:
            break
    items = []
    for i in range(0, len(ids), 50):
        items += get("https://www.googleapis.com/youtube/v3/videos?part=snippet,status,"
                     "contentDetails&id=" + ",".join(ids[i:i + 50]), tok).get("items", [])
    return items


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--token-env", default="YT_CH1_REFRESH_TOKEN")
    a = ap.parse_args()
    found = orphans(fetch(a.token_env), recorded_ids())
    print(json.dumps({"orphans": found}, ensure_ascii=False, indent=2))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
