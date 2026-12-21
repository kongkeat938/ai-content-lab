#!/usr/bin/env python3
"""Audit every post on the channel against what the manifest says it is.

K (2026-12-20): "ตรวจสอบให้ละเอียดทุกโพสต์". A manifest entry is a claim; this
script reads the channel itself and reports the difference. It never guesses: what
the API does not expose (the altered/synthetic flag is write-only) is reported as
"unknown", not "ok".

    python3 scripts/audit_posts.py --channel kongkeat
    python3 scripts/audit_posts.py --channel kongkeat --json artifacts/post_audit.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import set_ai_label as lab

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "content", "ch4_publish.json")


def seconds(iso: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def manifest_states() -> dict:
    if not os.path.exists(MANIFEST):
        return {}
    d = json.load(open(MANIFEST, encoding="utf-8"))
    items = d if isinstance(d, list) else (d.get("videos") or d.get("entries") or [])
    return {e["video_id"]: e for e in items if e.get("video_id")}


def playlists(token: str, channel_id: str) -> dict:
    out, page = {}, None
    while True:
        params = {"part": "snippet", "channelId": channel_id, "maxResults": "50"}
        if page:
            params["pageToken"] = page
        d = lab.call("playlists", token, params=params)
        for p in d.get("items", []):
            out[p["id"]] = p["snippet"]["title"]
        page = d.get("nextPageToken")
        if not page:
            break
    members = {}
    for pid in out:
        page = None
        while True:
            params = {"part": "contentDetails", "playlistId": pid, "maxResults": "50"}
            if page:
                params["pageToken"] = page
            d = lab.call("playlistItems", token, params=params)
            for it in d.get("items", []):
                members.setdefault(it["contentDetails"]["videoId"], []).append(out[pid])
            page = d.get("nextPageToken")
            if not page:
                break
    return members


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="kongkeat", choices=sorted(lab.CHANNELS))
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    env, channel_id = lab.CHANNELS[a.channel]
    token = lab.access_token(env)
    ids = lab.uploads(token, channel_id)
    items = []
    for i in range(0, len(ids), 50):
        d = lab.call("videos", token, params={
            "part": "snippet,status,statistics,contentDetails",
            "id": ",".join(ids[i:i + 50]), "maxResults": "50"})
        items += d.get("items", [])
    in_playlists = playlists(token, channel_id)
    man = manifest_states()

    now = datetime.now(timezone.utc)
    rows, problems = [], []
    for v in items:
        sn, st, sta, cd = v["snippet"], v["status"], v.get("statistics", {}), v["contentDetails"]
        dur = seconds(cd.get("duration"))
        desc = sn.get("description", "")
        age = (now - datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))).days
        row = {
            "id": v["id"],
            "title": sn["title"],
            "published": sn["publishedAt"][:10],
            "age_days": age,
            "privacy": st.get("privacyStatus"),
            "duration_min": round(dur / 60, 1),
            "views": int(sta.get("viewCount", 0)),
            "likes": int(sta.get("likeCount", 0)),
            "comments": int(sta.get("commentCount", 0)),
            "definition": cd.get("definition"),
            "caption": cd.get("caption") == "true",
            "lang": sn.get("defaultAudioLanguage"),
            "category": sn.get("categoryId"),
            "chapters": bool(re.search(r"(?m)^\d?\d:\d\d", desc)),
            "tts_note": "สังเคราะห์เสียง" in desc,
            "maxres_thumb": "maxres" in (sn.get("thumbnails") or {}),
            "desc_len": len(desc),
            "playlists": in_playlists.get(v["id"], []),
            "ai_label": "unknown (write-only field)",
            "manifest_state": (man.get(v["id"]) or {}).get("state"),
        }
        rows.append(row)
        if row["privacy"] == "public" and dur > 600 and not row["chapters"]:
            problems.append(f"{v['id']} public {row['duration_min']} min with no chapters")
        if row["views"] == 0 and age >= 3:
            problems.append(f"{v['id']} 0 views after {age} d ({row['privacy']})")
        if not row["playlists"]:
            problems.append(f"{v['id']} in no playlist")
        if row["definition"] != "hd":
            problems.append(f"{v['id']} definition={row['definition']}")
        if row["lang"] != "th":
            problems.append(f"{v['id']} defaultAudioLanguage={row['lang']}")
        ms = row["manifest_state"]
        if ms and ms != row["privacy"] and not (ms == "published" and row["privacy"] == "public"):
            problems.append(f"{v['id']} manifest says {ms}, YouTube says {row['privacy']}")

    rows.sort(key=lambda r: r["published"], reverse=True)
    print(f"{len(rows)} videos · public {sum(r['privacy'] == 'public' for r in rows)}"
          f" · unlisted {sum(r['privacy'] == 'unlisted' for r in rows)}"
          f" · private {sum(r['privacy'] == 'private' for r in rows)}")
    print(f"{'id':12} {'date':10} {'priv':8} {'min':>5} {'views':>7} {'ch':3} {'tts':3} {'pl':2} title")
    for r in rows:
        print(f"{r['id']:12} {r['published']:10} {r['privacy']:8} {r['duration_min']:5} "
              f"{r['views']:7} {'y' if r['chapters'] else '-':3} {'y' if r['tts_note'] else '-':3} "
              f"{len(r['playlists']):2} {r['title'][:52]}")
    print(f"\nproblems: {len(problems)}")
    for p in problems:
        print("  " + p)
    if a.json:
        os.makedirs(os.path.dirname(os.path.join(ROOT, a.json)) or ".", exist_ok=True)
        json.dump({"channel": a.channel, "checked_at": now.isoformat(), "videos": rows,
                   "problems": problems},
                  open(os.path.join(ROOT, a.json), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"wrote {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
