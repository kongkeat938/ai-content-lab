#!/usr/bin/env python3
"""Change the privacy (and optionally the title) of a video already on the channel.

K reviews a clip as `unlisted` and then says yes; this flips it to public without
re-uploading the file (videos.insert has its own daily quota, videos.update does
not). The channel's refresh token is the same one publish_batch uses.

    python3 scripts/set_privacy.py --video-id slV9LDgruRQ --privacy public
    python3 scripts/set_privacy.py --video-id slV9LDgruRQ --title "the clean title"

`videos.update` replaces the whole part it is given, so a title change reads the
current snippet first and writes it back with only the title replaced -- otherwise
the description, tags and category would be wiped.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publish_batch  # noqa: E402 -- one token refresh for the whole repo

SNIPPET_KEYS = ("title", "description", "tags", "categoryId", "defaultLanguage")


def _call(method: str, url: str, token: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-id", required=True)
    ap.add_argument("--privacy", choices=["public", "unlisted", "private"])
    ap.add_argument("--title")
    ap.add_argument("--channel", default="kongkeat-story")
    a = ap.parse_args()
    if not a.privacy and not a.title:
        ap.error("give --privacy, --title, or both")

    token = publish_batch.access_token(a.channel)
    base = "https://www.googleapis.com/youtube/v3/videos"
    body: dict = {"id": a.video_id}
    parts = []

    if a.privacy:
        # videos.update replaces the whole status, so the disclosure
        # must ride along or the video loses it (K's standing directive).
        body["status"] = {"privacyStatus": a.privacy, "containsSyntheticMedia": True}
        parts.append("status")

    if a.title:
        q = urllib.parse.urlencode({"part": "snippet", "id": a.video_id})
        try:
            items = _call("GET", f"{base}?{q}", token).get("items") or []
        except urllib.error.HTTPError as exc:
            print(f"videos.list failed: {exc.code} {exc.read().decode()[:300]}",
                  file=sys.stderr)
            return 1
        if not items:
            print(f"no video {a.video_id} visible to this channel", file=sys.stderr)
            return 1
        snippet = items[0]["snippet"]
        body["snippet"] = {k: snippet[k] for k in SNIPPET_KEYS if k in snippet}
        body["snippet"]["title"] = a.title
        parts.append("snippet")

    q = urllib.parse.urlencode({"part": ",".join(parts)})
    try:
        got = _call("PUT", f"{base}?{q}", token, body)
    except urllib.error.HTTPError as exc:
        print(f"videos.update failed: {exc.code} {exc.read().decode()[:300]}",
              file=sys.stderr)
        return 1

    # videos.update answers with only the parts it was asked for: a privacy-only
    # call has no snippet and reading it crashed the job after the change landed
    # (measured 2026-12-13).
    title = (got.get("snippet") or {}).get("title")
    print(f"{a.video_id} is now {got['status']['privacyStatus']}"
          + (f" | title: {title}" if title else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
