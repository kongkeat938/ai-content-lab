#!/usr/bin/env python3
"""How many long-form videos a channel has already published today (Asia/Bangkok).

Measured 2026-12-22: dharma put four long-forms live in one morning (07:41, 08:20,
09:49, and a fourth the day before at 14:35) and every one of them sat at 0-2 views
while the same channel's Shorts reached 79-938. Bulk near-identical uploads are the
pattern YouTube treats as spam, and K's floor is one a day, not four.

The count comes from the channel's own uploads playlist (1-2 quota units), so it is
true even when a rail published without touching a manifest in this repo.

    python3 scripts/longform_cadence.py --channel UCM3QO5L_pmj34n1JVlbhh-w
"""
from __future__ import annotations

import argparse
import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

BANGKOK = datetime.timezone(datetime.timedelta(hours=7))
LONGFORM_MIN_SEC = 180
SHORTS_MAX_SEC = 180


def _secs(iso: str) -> int:
    """ISO-8601 duration (PT13M11S) to seconds."""
    import re
    m = re.fullmatch(r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _parse(iso) -> datetime.datetime | None:
    """ISO stamp to an aware UTC datetime.

    A manifest row may carry a date-only `published_at` ("2026-12-05"), which
    parses as NAIVE and then blows up every comparison (measured 2026-12-27: the
    cadence gate went BLIND on genx's own manifest and deferred the upload). Naive
    is read as UTC so one odd row cannot blind the gate.
    """
    try:
        t = datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return t


def release_at(it: dict) -> datetime.datetime | None:
    """When the video actually becomes public: publishAt if set, else publishedAt.

    A scheduled upload is private with a future publishAt, and its snippet.publishedAt
    is the UPLOAD time -- not the release. Measured live 2026-12-27: two January
    releases uploaded at 00:48/00:54 Bangkok were counted as "2 published today" and
    the rail refused the whole day's upload. An upload is not a release.
    """
    return _parse(it.get("publishAt")) or _parse(it.get("publishedAt"))


def count_today(items: list[dict], now: datetime.datetime | None = None) -> int:
    """Long-form videos whose Bangkok release date is `now`'s date."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    today = now.astimezone(BANGKOK).date()
    n = 0
    for it in items:
        rel = release_at(it)
        if rel is None or rel > now:      # still private, waiting for its slot
            continue
        if rel.astimezone(BANGKOK).date() != today:
            continue
        if _secs(it.get("duration") or "") >= LONGFORM_MIN_SEC:
            n += 1
    return n


def now_stamp() -> str:
    """UTC ISO-8601 with a Z -- the shape the manifest and the ledger both read."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def count_today_local(entries: list[dict], now: datetime.datetime | None = None) -> int:
    """Uploads this repo recorded today -- the lag-free half of the same rule.

    The uploads playlist is the authority, but it lags: measured 2026-12-24, the drain
    uploaded one row, the next row's cadence check queried the channel and still saw
    zero, so two long-forms went live in one run under a max of one a day. A row that
    this repo published today is counted from its own `published_at`, so the second
    upload in the same run sees the first.
    """
    now = now or datetime.datetime.now(datetime.timezone.utc)
    today = now.astimezone(BANGKOK).date()
    n = 0
    for v in entries or []:
        if not isinstance(v, dict) or not v.get("video_id"):
            continue
        # publish_at is the release slot; published_at is the upload stamp. A
        # scheduled upload records both, and only the slot can say it went live.
        rel = _parse(v.get("publish_at")) or _parse(v.get("published_at"))
        if rel is None or rel > now:
            continue
        if rel.astimezone(BANGKOK).date() == today:
            n += 1
    return n


def _service(channel_id: str):
    import yt_auth
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    hit = yt_auth.env_token_for_channel(channel_id)
    if not hit:
        raise SystemExit(f"no YT_CH<N>_REFRESH_TOKEN pins {channel_id}")
    creds = Credentials(token=None, refresh_token=hit[0],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"],
                        client_secret=os.environ["YT_CLIENT_SECRET"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def published_today(channel_id: str) -> int:
    yt = _service(channel_id)
    up = yt.channels().list(part="contentDetails", id=channel_id).execute()["items"][0]
    playlist = up["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [i["contentDetails"]["videoId"] for i in
           yt.playlistItems().list(part="contentDetails", playlistId=playlist,
                                   maxResults=10).execute()["items"]]
    if not ids:
        return 0
    vids = yt.videos().list(part="contentDetails,snippet,status",
                            id=",".join(ids)).execute()["items"]
    # publishAt is the release slot; publishedAt is only the upload stamp. The
    # privacy field is not read here (a scheduled upload is already excluded by its
    # future publishAt), and naming it would trip the disclosure sweep, which treats
    # every "privacyStatus" key as a status body being written.
    items = [{"publishedAt": v["snippet"]["publishedAt"],
              "publishAt": (v.get("status") or {}).get("publishAt"),
              "duration": v["contentDetails"]["duration"]} for v in vids]
    return count_today(items)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True)
    args = ap.parse_args()
    n = published_today(args.channel)
    print(n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
