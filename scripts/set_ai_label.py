#!/usr/bin/env python3
"""Disclose every video on a channel as altered/synthetic content.

K (2026-12-20): "ติดป้ายทั้งช่องเลย". YouTube keeps the answer in
`video.status.containsSyntheticMedia`, which is WRITE-ONLY: `videos.list` never
returns it, so the only proof after a write is the echo of the write and the
watch page ("How this was made"). Because it cannot be read back, this script
never guesses: it prints what it will change, and with `--apply` it sends the
complete status object back, so privacy, licence and embeddability survive.

    python3 scripts/set_ai_label.py --channel kongkeat          # dry run
    python3 scripts/set_ai_label.py --channel kongkeat --apply  # write

Exit: 0 all videos carry the flag (or a dry run listed them), 1 a write failed,
2 usage/auth error.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

CHANNELS = {
    "kongkeat": ("YT_CH4_REFRESH_TOKEN", "UC7gCIu4G_7QCEJ8hJ-34zoQ"),
}

API = "https://www.googleapis.com/youtube/v3/"


def _client() -> tuple:
    cid = (os.environ.get("YT_CLIENT_ID") or "").strip()
    secret = (os.environ.get("YT_CLIENT_SECRET") or "").strip()
    if cid and secret:
        return cid, secret
    raw = (os.environ.get("CLIENT_SECRET") or "").strip()
    if raw:
        doc = json.loads(raw)
        for key in ("web", "installed"):
            section = doc.get(key)
            if isinstance(section, dict) and section.get("client_id"):
                return section["client_id"], section["client_secret"]
    raise SystemExit("2: set YT_CLIENT_ID + YT_CLIENT_SECRET, or CLIENT_SECRET.")


def access_token(env: str) -> str:
    cid, secret = _client()
    data = urllib.parse.urlencode({
        "client_id": cid, "client_secret": secret,
        "refresh_token": os.environ[env], "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=data, timeout=30) as fh:
        return json.load(fh)["access_token"]


def call(path: str, token: str, method: str = "GET", body: dict | None = None,
         params: dict | None = None) -> dict:
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as fh:
            return json.load(fh)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise SystemExit(f"2: {method} {path} -> {exc.code} {detail}")


def uploads(token: str, channel_id: str) -> list[str]:
    ch = call("channels", token, params={"part": "contentDetails", "id": channel_id})
    items = ch.get("items") or []
    if not items:
        raise SystemExit("2: the token cannot see that channel")
    playlist = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = [], None
    while True:
        params = {"part": "contentDetails", "playlistId": playlist, "maxResults": "50"}
        if page:
            params["pageToken"] = page
        d = call("playlistItems", token, params=params)
        ids += [i["contentDetails"]["videoId"] for i in d.get("items", [])]
        page = d.get("nextPageToken")
        if not page:
            return ids


def statuses(token: str, ids: list[str]) -> list[dict]:
    out = []
    for i in range(0, len(ids), 50):
        d = call("videos", token, params={
            "part": "status,snippet", "id": ",".join(ids[i:i + 50]), "maxResults": "50"})
        out += d.get("items", [])
    return out


def writable(status: dict) -> dict:
    keep = ("privacyStatus", "license", "embeddable", "publicStatsViewable",
            "selfDeclaredMadeForKids", "publishAt")
    body = {k: status[k] for k in keep if k in status}
    body["containsSyntheticMedia"] = True
    return body


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="kongkeat", choices=sorted(CHANNELS))
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    env, channel_id = CHANNELS[a.channel]
    token = access_token(env)
    ids = uploads(token, channel_id)
    items = statuses(token, ids)
    print(f"{a.channel}: {len(items)} videos")
    bad = 0
    for v in items:
        st = v["status"]
        print(f"  {v['id']}  {st.get('privacyStatus'):9} embed={st.get('embeddable')} "
              f"lic={st.get('license')}  {v['snippet']['title'][:48]}")
        if not a.apply:
            continue
        echo = call("videos", token, method="PUT",
                    params={"part": "status"}, body={"id": v["id"], "status": writable(st)})
        got = (echo.get("status") or {})
        ok = got.get("containsSyntheticMedia") is True and \
            got.get("privacyStatus") == st.get("privacyStatus")
        print(f"    -> flag={got.get('containsSyntheticMedia')} privacy={got.get('privacyStatus')}"
              f"{'' if ok else '  MISMATCH'}")
        bad += 0 if ok else 1
    if a.apply:
        print(f"applied to {len(items) - bad}/{len(items)}")
    else:
        print("dry run: nothing written (pass --apply)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
