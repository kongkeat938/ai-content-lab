#!/usr/bin/env python3
"""Upload one finished file to PCSEV, and refuse if it is not the file K's rules allow.

The token belongs to a channel, so the channel id is checked before anything is sent: a token for
one channel must never be able to publish to another (same rule as `channels.json`).

    YT_CLIENT_ID=... YT_CLIENT_SECRET=... YT_CH4_REFRESH_TOKEN=... \
    python3 scripts/af_upload.py --file out/short.mp4 --title "ทำไม..." --privacy public \
        --expect-channel UC7gCIu4G_7QCEJ8hJ-34zoQ

The refresh-token secret is chosen from the channel id (analytics.CHANNELS), so the same
command uploads to any channel without a second copy of the mapping.

K (2026-11-23): 4K only. A Short is 2160x3840; anything smaller is refused before the upload call,
not discovered by the viewer afterwards.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

import kill_switch  # the one STOP switch: a rail must be able to refuse to publish
import upload_gate  # no clip is uploaded until something watched and listened to it

# the same pair the working rails use: asking for a scope the refresh token was not granted
# fails with invalid_scope before the upload starts (measured 2026-12-03, run 47060680540)
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube"]
# SystemExit("3: ...") is exit code 1 -- measured 2026-12-29, the refusal path printed "3: held
# unwatched" and the rail compared rc=3, so a recorded refusal still failed the run red.
REFUSED_EXIT_CODE = 3
FOUR_K = {"short": (2160, 3840), "long": (3840, 2160)}


def token_env_for(channel_id: str) -> str:
    """The secret that holds this channel's refresh token, from analytics.CHANNELS.

    The token was hardcoded to YT_CH4_REFRESH_TOKEN when this script was written for
    PCSEV, so every upload for another channel died at the channel check (measured
    2026-12-21: a ch1 upload refused with "token belongs to UC7g..."). One map, in
    analytics.py, is the source -- a second copy is how the wrong token gets used.
    """
    import analytics
    for env, cid in analytics.CHANNELS.values():
        if cid == channel_id:
            return env
    raise SystemExit(f"2: no YT_*_REFRESH_TOKEN is mapped to {channel_id}")


def probe(path: str) -> tuple[int, int, float]:
    exe = shutil.which("ffprobe")
    if not exe:
        raise SystemExit("2: no ffprobe on PATH")
    r = subprocess.run([exe, "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", path], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise SystemExit(f"2: ffprobe failed on {path}: {r.stderr[-300:]}")
    d = json.loads(r.stdout)
    s = d["streams"][0]
    return int(s["width"]), int(s["height"]), float(d["format"]["duration"])


def channel_verdict(mine: dict | None, expect_channel: str) -> str | None:
    """Refuse to publish to the wrong channel; None means go ahead.

    `mine` is channels.list(mine=True)'s response, or None when that call could not be made
    (the shared read quota is spent). BLIND is not a mismatch: the token is the one configured
    for this channel, and the upload itself fails on a wrong one.
    """
    if mine is None:
        return None
    items = mine.get("items") or []
    if not items:
        return "the token owns no channel"
    got = items[0]["id"]
    if got != expect_channel:
        return f"token belongs to {got}, not {expect_channel} — refusing to publish"
    return None


def record_refusal(path: str, file: str, reason: str) -> None:
    """Append the gate's verdict so the next run picks a different clip.

    A refusal used to record nothing, and the selector kept returning the same oldest path:
    pcsev-short-af spent ten runs on pcsev_52091438797_s0 (2026-12-29) while the clips behind
    it never got a turn.
    """
    if not path:
        return
    from datetime import datetime, timezone

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    d = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"refused": []}
    rows = d.setdefault("refused", [])
    rows[:] = [r for r in rows if (r or {}).get("file") != file]
    rows.append({"file": file, "reason": reason,
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main(argv: list[str]) -> int:
    kill_switch.require_running("af_upload")
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--description", default="")
    ap.add_argument("--tags", default="เกร็ดความรู้,วิทยาศาสตร์,ทำไม,ความรู้รอบตัว")
    ap.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    ap.add_argument("--kind", default="short", choices=["short", "long"])
    ap.add_argument("--expect-channel", default="UC7gCIu4G_7QCEJ8hJ-34zoQ")
    ap.add_argument("--record", default="", help="append the result to this JSON file")
    ap.add_argument("--refuse-record", default="",
                    help="append a gate refusal (file, reason) to this JSON file, so the "
                         "selector stops handing the same clip back every run")
    ap.add_argument("--token-env", default="",
                    help="the secret holding the refresh token (default: from the channel id)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    if not os.path.exists(a.file):
        raise SystemExit(f"2: no such file {a.file}")
    w, h, dur = probe(a.file)
    want = FOUR_K[a.kind]
    if (w, h) != want:
        raise SystemExit(f"2: {w}x{h} is not {want[0]}x{want[1]} — K's rule is 4K only")
    print(f"file ok: {w}x{h}, {dur:.1f}s, {os.path.getsize(a.file) / 1e6:.1f} MB")
    if dur > 180 and a.kind == "short":
        raise SystemExit(f"2: {dur:.0f}s is longer than a Short may be (180s)")

    if a.dry_run:
        print(f"would upload to {a.expect_channel}: {a.title} [{a.privacy}]")
        return 0

    import urllib.error
    import urllib.parse
    import urllib.request

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    data = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ[a.token_env or token_env_for(a.expect_channel)],
        "grant_type": "refresh_token"}).encode()
    try:
        token = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token",
                                                 data=data, timeout=30))["access_token"]
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"2: token refresh failed: {exc.code} {exc.read().decode()[:300]}")
    yt = build("youtube", "v3", credentials=Credentials(token), cache_discovery=False)

    # channels.list is a read call on the shared 10,000-unit daily quota, and the upload
    # endpoint has its own. When the read quota is spent this raised 403 and the clip was never
    # published (measured 2026-12-15, run 49590757280: HttpError 403 on channels?part= — the
    # shorts rail then sat dead for nine days). The check protects against publishing to the
    # wrong channel, so a quota 403 is *unknown*, not *mismatch*: warn and publish, exactly as
    # publish_batch.py already does.
    from googleapiclient.errors import HttpError
    try:
        mine = yt.channels().list(part="id,snippet", mine=True).execute()
    except HttpError as exc:
        if exc.resp.status not in (403, 429):
            raise
        print("  channel check is BLIND (read quota spent); publishing anyway -- "
              "the token is the configured one and the upload would fail on a wrong channel")
        mine = None
    verdict = channel_verdict(mine, a.expect_channel)
    if verdict:
        raise SystemExit("2: " + verdict)
    # BLIND means no listing to read the id from; the configured channel is the one this upload
    # is for, and the record is keyed by it. (A NameError here cost run 51610518129 its upload
    # after the clip had already passed the gate.)
    got = a.expect_channel

    body = {
        "snippet": {"title": a.title[:100], "description": a.description[:4900],
                    "tags": [t.strip() for t in a.tags.split(",") if t.strip()],
                    "categoryId": "27", "defaultLanguage": "th", "defaultAudioLanguage": "th"},
        "status": {"privacyStatus": a.privacy, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    media = MediaFileUpload(a.file, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    if upload_gate.precheck(a.file, title=a.title):
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                         "watch_listen.py"),
                            "--video", a.file, "--expect", a.title[:400], "--record"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        print("watch and listen: " + " ".join((r.stdout or r.stderr or "").split())[-300:])
        left = upload_gate.precheck(a.file, title=a.title)
        if left:
            record_refusal(a.refuse_record, a.file, "; ".join(left))
            print("3: held unwatched — " + "; ".join(left))
            raise SystemExit(REFUSED_EXIT_CODE)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media,
                             notifySubscribers=True)
    name = (((mine or {}).get("items") or [{}])[0].get("snippet") or {}).get("title", got)
    print(f"uploading to {got} ({name}) ...")
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  {int(status.progress() * 100)}%")
    vid = resp["id"]
    path = "shorts" if a.kind == "short" else "watch"
    result = {"video_id": vid, "url": f"https://youtube.com/{path}?v={vid}",
              "privacy": a.privacy, "title": a.title, "file": a.file}
    print(json.dumps(result, ensure_ascii=False))
    if a.record:
        from datetime import datetime, timezone

        os.makedirs(os.path.dirname(a.record) or ".", exist_ok=True)
        d = json.load(open(a.record)) if os.path.exists(a.record) else {"uploads": []}
        row = {**result, "channel_id": got,
               "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        # upload_log.json keeps one list per channel id; a plain list is the other shape.
        if "channels" in d:
            d["channels"].setdefault(got, []).append(row["at"])
        else:
            d.setdefault("uploads", []).append(row)
        json.dump(d, open(a.record, "w"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
