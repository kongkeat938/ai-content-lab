#!/usr/bin/env python3
"""Add the image credits to a live video's description.

Attribution has to be fixable after upload: a description is written once by the
publisher, and CC BY-SA requires the creator, the licence and the source to reach
the viewer. This tool appends the block `attribution.py` builds from the same spec
the video was cut from, and does nothing if the block is already there.

    YT_CLIENT_ID=... YT_CLIENT_SECRET=... YT_CH4_REFRESH_TOKEN=... \
    python3 scripts/set_description.py --video-id <id> --spec content/af_longform/x/spec.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import attribution

SCOPES = ["https://www.googleapis.com/auth/youtube"]
CHANNEL = "UC7gCIu4G_7QCEJ8hJ-34zoQ"
CAP = 5000


def youtube():
    import urllib.error
    import urllib.parse
    import urllib.request

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    data = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_CH4_REFRESH_TOKEN"],
        "grant_type": "refresh_token"}).encode()
    try:
        token = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token",
                                                 data=data, timeout=30))["access_token"]
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"2: token refresh failed: {exc.code} {exc.read().decode()[:300]}")
    return build("youtube", "v3", credentials=Credentials(token), cache_discovery=False)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-id", required=True)
    ap.add_argument("--spec", help="spec.json the video was built from")
    ap.add_argument("--text-file", help="replace the description with this file")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    yt = youtube()
    mine = yt.channels().list(part="id", mine=True).execute().get("items") or []
    if not mine or mine[0]["id"] != CHANNEL:
        raise SystemExit(f"2: token belongs to {mine[0]['id'] if mine else 'nothing'}, "
                         f"not {CHANNEL} — refusing")

    got = yt.videos().list(part="snippet", id=a.video_id).execute().get("items") or []
    if not got:
        raise SystemExit(f"2: no video {a.video_id} on this channel")
    snip = got[0]["snippet"]
    current = snip.get("description", "")

    if a.text_file:
        with open(a.text_file, encoding="utf-8") as fh:
            new = fh.read()[:CAP]
    else:
        if not a.spec:
            raise SystemExit("2: give --spec or --text-file")
        block = attribution.credits_block(a.spec)
        if not block:
            raise SystemExit("2: the spec names no images")
        if block.splitlines()[0] in current:
            print("credits already in the description — nothing to do")
            return 0
        new = (current + "\n\n" + block)[:CAP]

    if a.dry_run:
        print(new)
        return 0

    body = {"id": a.video_id,
            "snippet": {"title": snip["title"], "description": new,
                        "categoryId": snip.get("categoryId", "22"),
                        "tags": snip.get("tags", [])[:500]}}
    yt.videos().update(part="snippet", body=body).execute()
    print(f"updated {a.video_id}: {len(current)} -> {len(new)} characters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
