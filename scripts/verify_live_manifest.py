#!/usr/bin/env python3
"""Every video id in a manifest must exist on the channel it claims to be published on.

This is the guard for the defect that actually cost us: on 2026-12-02 a manifest said
`night_dharma_01` was published, its recorded length was 98.9 minutes, and the video
live on the channel was 30.4 minutes -- the rebuild had never been uploaded and nothing
noticed for days. An offline check cannot see that, because the manifest is the only
witness. So ask the channel.

    python3 scripts/verify_live_manifest.py --channel dharma [--channel genx]

Exit 0 = every id is live, 1 = at least one id is missing from the channel, 2 = blind
(no token / API unreachable). A blind check must never look like a pass.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

MANIFESTS = {"genx": "content/ch1_publish.json", "dharma": "content/ch2_publish.json"}
TOKENS = {"genx": "YT_CH1_REFRESH_TOKEN", "dharma": "YT_CH2_REFRESH_TOKEN"}


def compare(manifest_ids: list[str], live_ids: set[str]) -> list[str]:
    return [i for i in manifest_ids if i not in live_ids]


def _token(env: str) -> str:
    data = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ[env], "grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data=data))["access_token"]


def _get(url: str, token: str) -> dict:
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + token})))


def live_ids(token: str) -> set[str]:
    ch = _get("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true", token)
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = set(), ""
    while True:
        q = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}
        if page:
            q["pageToken"] = page
        d = _get("https://www.googleapis.com/youtube/v3/playlistItems?" + urllib.parse.urlencode(q), token)
        ids |= {i["contentDetails"]["videoId"] for i in d.get("items", [])}
        page = d.get("nextPageToken", "")
        if not page:
            return ids


def manifest_ids(path: str) -> list[str]:
    data = json.load(open(path, encoding="utf-8"))
    rows = data.get("videos") or []
    rows = list(rows.values()) if isinstance(rows, dict) else rows
    return [r["video_id"] for r in rows if isinstance(r, dict) and r.get("video_id")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", action="append", choices=list(MANIFESTS))
    a = ap.parse_args()
    bad = 0
    for chan in a.channel or list(MANIFESTS):
        env = TOKENS[chan]
        if not os.environ.get(env) or not os.environ.get("YT_CLIENT_ID"):
            print(f"BLIND {chan}: {env} is not set -- cannot check the manifest")
            return 2
        try:
            live = live_ids(_token(env))
        except Exception as exc:  # noqa: BLE001
            print(f"BLIND {chan}: {exc}")
            return 2
        ids = manifest_ids(MANIFESTS[chan])
        missing = compare(ids, live)
        print(f"{chan}: {len(ids)} manifest ids, {len(live)} live uploads, "
              f"{len(missing)} missing")
        for m in missing:
            print(f"  MISSING from the channel: {m}")
        bad += len(missing)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
