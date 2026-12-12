#!/usr/bin/env python3
"""Change the privacy of a video that is already on the channel.

K reviews a clip as `unlisted` and then says yes; this flips it to public without
re-uploading the file (videos.insert has its own daily quota, videos.update does
not). The channel's refresh token is the same one publish_batch uses.

    python3 scripts/set_privacy.py --video-id slV9LDgruRQ --privacy public
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import publish_batch  # noqa: E402 -- one token refresh for the whole repo


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-id", required=True)
    ap.add_argument("--privacy", required=True,
                    choices=["public", "unlisted", "private"])
    ap.add_argument("--channel", default="kongkeat-story")
    a = ap.parse_args()

    token = publish_batch.access_token(a.channel)
    body = json.dumps({"id": a.video_id,
                       "status": {"privacyStatus": a.privacy}}).encode()
    req = urllib.request.Request(
        "https://www.googleapis.com/youtube/v3/videos?part=status",
        data=body, method="PUT",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status = json.load(r)["status"]["privacyStatus"]
    except urllib.error.HTTPError as exc:
        print(f"videos.update failed: {exc.code} {exc.read().decode()[:300]}",
              file=sys.stderr)
        return 1
    print(f"{a.video_id} is now {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
