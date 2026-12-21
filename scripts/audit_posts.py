#!/usr/bin/env python3
"""Audit every post on every channel against what the manifest says it is.

K (2026-12-20): "ตรวจสอบให้ละเอียดทุกโพสต์". A manifest entry is a claim; this script
reads the channel itself and reports the difference. It never guesses: the
altered/synthetic flag is write-only (`videos.list` never returns it), so the label is
read from `content/ai_labels.json` -- the write echo Google gave us -- and a post that is
not in the ledger is reported as **not labelled**, not as unknown.

    python3 scripts/audit_posts.py                      # all four channels, table + summary
    python3 scripts/audit_posts.py --channel ch2        # one channel
    python3 scripts/audit_posts.py --json artifacts/post_audit.json --md docs/AUDIT-POSTS.md

Quota: ~2 units per 50 videos plus 1-2 per playlist; a channel with no playlists read
(`--no-playlists`) costs about 12 units for 280 posts.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ai_label  # noqa: E402

MANIFESTS = {
    "ch1": "content/ch1_publish.json", "ch2": "content/ch2_publish.json",
    "ch3": "content/ch3_publish.json", "ch4": "content/ch4_publish.json",
}
ALIASES = {"kongkeat": "ch4", "genx": "ch1", "dharma": "ch2", "music": "ch3"}


def seconds(iso: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def manifest_states(slug: str) -> dict:
    path = os.path.join(ROOT, MANIFESTS.get(slug, ""))
    if not os.path.exists(path):
        return {}
    doc = json.load(open(path, encoding="utf-8"))
    items = doc if isinstance(doc, list) else (doc.get("videos") or doc.get("entries") or [])
    return {e["video_id"]: e for e in items if e.get("video_id")}


def playlists(yt) -> dict:
    """video id -> playlist titles it belongs to."""
    titles, page = {}, None
    while True:
        res = ai_label.call(yt.playlists().list(part="snippet", mine=True, maxResults=50,
                                                pageToken=page))
        for p in res.get("items", []):
            titles[p["id"]] = p["snippet"]["title"]
        page = res.get("nextPageToken")
        if not page:
            break
    members = {}
    for pid in titles:
        page = None
        while True:
            res = ai_label.call(yt.playlistItems().list(part="contentDetails",
                                                        playlistId=pid, maxResults=50,
                                                        pageToken=page))
            for it in res.get("items", []):
                members.setdefault(it["contentDetails"]["videoId"], []).append(titles[pid])
            page = res.get("nextPageToken")
            if not page:
                break
    return members


def audit_channel(slug: str, yt, labelled: dict, with_playlists: bool) -> tuple:
    _, ids = ai_label.uploads(yt)
    items = []
    for i in range(0, len(ids), 50):
        res = ai_label.call(yt.videos().list(part="snippet,status,statistics,contentDetails",
                                             id=",".join(ids[i:i + 50])))
        items += res.get("items", [])
    in_playlists = playlists(yt) if with_playlists else {}
    man = manifest_states(slug)
    now = datetime.now(timezone.utc)
    rows, problems = [], []
    for v in items:
        sn, st, sta, cd = v["snippet"], v["status"], v.get("statistics", {}), v["contentDetails"]
        dur = seconds(cd.get("duration"))
        desc = sn.get("description", "")
        age = (now - datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))).days
        row = {
            "id": v["id"], "slug": slug, "title": sn["title"],
            "published": sn["publishedAt"][:10], "age_days": age,
            "privacy": st.get("privacyStatus"),
            "publish_at": st.get("publishAt"),
            "scheduled": bool(st.get("publishAt") and st.get("publishAt") > now.strftime(
                "%Y-%m-%dT%H:%M:%SZ") and st.get("privacyStatus") == "private"),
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
            "ai_label": v["id"] in labelled,
            "manifest_state": (man.get(v["id"]) or {}).get("state"),
        }
        rows.append(row)
        if row["privacy"] == "public" and dur > 600 and not row["chapters"]:
            problems.append(f"{v['id']} public {row['duration_min']} min with no chapters")
        if row["views"] == 0 and age >= 3:
            problems.append(f"{v['id']} 0 views after {age} d ({row['privacy']})")
        if with_playlists and not row["playlists"]:
            problems.append(f"{v['id']} in no playlist")
        if row["definition"] != "hd":
            problems.append(f"{v['id']} definition={row['definition']}")
        if row["lang"] != "th":
            problems.append(f"{v['id']} defaultAudioLanguage={row['lang']}")
        if row["privacy"] == "public" and not row["ai_label"]:
            problems.append(f"{v['id']} public and not AI-labelled")
        ms = row["manifest_state"]
        # A private post with a future publishAt is SCHEDULED, not wrong: the daily
        # uploads sit private until 19:30 Thai. Reading publishAt is the difference
        # between five "mismatches" and none (measured 2026-12-21).
        consistent = {("published", "public"), ("withdrawn", "private"),
                      ("private", "private"), ("unlisted", "unlisted")}
        if (ms and ms != row["privacy"] and not row["scheduled"]
                and (ms, row["privacy"]) not in consistent):
            problems.append(f"{v['id']} manifest says {ms}, YouTube says {row['privacy']}")
    rows.sort(key=lambda r: r["published"], reverse=True)
    return rows, problems


def duplicate_titles(rows: list) -> list:
    """One live title should be one video *within a channel* (K: ห้ามซ้ำ).

    Two channels may legitimately share a title; the same channel twice may not.
    """
    seen = {}
    for r in rows:
        key = (r["slug"], re.sub(r"\s+", " ", r["title"]).strip().lower())
        seen.setdefault(key, []).append(r["id"])
    return [f"{key[0]} same title on {len(ids)} posts: {', '.join(ids[:5])}"
            for key, ids in seen.items() if len(ids) > 1]


def summary_line(slug: str, rows: list, problems: list) -> str:
    return (f"{slug}: {len(rows)} posts · public {sum(r['privacy'] == 'public' for r in rows)}"
            f" · unlisted {sum(r['privacy'] == 'unlisted' for r in rows)}"
            f" · private {sum(r['privacy'] == 'private' and not r['scheduled'] for r in rows)}"
            f" · scheduled {sum(r['scheduled'] for r in rows)}"
            f" · labelled {sum(r['ai_label'] for r in rows)}"
            f" · views {sum(r['views'] for r in rows):,}"
            f" · problems {len(problems)}")


def markdown(rows: list, problems: list, channels: dict) -> str:
    out = ["# Audit of every post", "",
           f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} by "
           "`scripts/audit_posts.py` (one writer). Live from the Data API; `label` = the id "
           "is in `content/ai_labels.json` (the flag itself is write-only).", ""]
    for slug, (r, p) in channels.items():
        out.append(summary_line(slug, r, p))
    out += ["", f"## Problems ({len(problems)})", ""]
    out += [f"- {p}" for p in problems[:400]]
    if len(problems) > 400:
        out.append(f"- … {len(problems) - 400} more")
    out += ["", "## Every post (newest first)", "",
            "| # | id | ch | date | priv | label | min | views | ch | tts | title |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        out.append(f"| {i} | `{r['id']}` | {r['slug']} | {r['published']} | {r['privacy']} | "
                   f"{'AI' if r['ai_label'] else '—'} | {r['duration_min']} | {r['views']:,} | "
                   f"{'y' if r['chapters'] else '-'} | {'y' if r['tts_note'] else '-'} | "
                   f"{r['title'][:60].replace('|', '/')} |")
    return "\n".join(out) + "\n"


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description="audit every post")
    ap.add_argument("--channel", default="all",
                    help="all | ch1..ch4 | kongkeat/genx/dharma/music")
    ap.add_argument("--json", default="")
    ap.add_argument("--md", default="")
    ap.add_argument("--no-playlists", action="store_true",
                    help="skip playlist membership (saves ~1 unit per playlist)")
    a = ap.parse_args(argv)
    wanted = None if a.channel == "all" else ALIASES.get(a.channel, a.channel)
    labelled = ai_label.load_ledger().get("labelled", {})
    per_channel, all_rows, all_problems, errors = {}, [], [], {}
    for slug, env, refresh in ai_label.channels():
        if wanted and slug != wanted:
            continue
        try:
            yt = ai_label.service(refresh)
            rows, problems = audit_channel(slug, yt, labelled, not a.no_playlists)
        except Exception as err:  # noqa: BLE001 - one dead token must not hide the rest
            # A 403 from the Data API is nearly always quotaExceeded, and the message is
            # cut at 160 chars before the word "quota" appears, so four dead channels read
            # like four broken tokens (run 50731732886). Say which one it is.
            errors[slug] = ("quota exhausted (403 quotaExceeded) -- the Data API resets at "
                            "08:00 UTC; nothing was read, so this is BLIND, not clean"
                            if ai_label.is_quota_error(err) else str(err)[:160])
            print(f"{slug}: cannot read -- {errors[slug]}")
            continue
        per_channel[slug] = (rows, problems)
        all_rows += rows
        all_problems += problems
        print(summary_line(slug, rows, problems))
    if not all_rows:
        print("nothing read -- refusing to report a clean audit")
        return 2
    dups = duplicate_titles(all_rows)
    all_problems += dups
    print(f"total: {len(all_rows)} posts · labelled {sum(r['ai_label'] for r in all_rows)}"
          f" · duplicate titles {len(dups)} · problems {len(all_problems)}")
    if a.json:
        path = os.path.join(ROOT, a.json)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        json.dump({"checked_at": datetime.now(timezone.utc).isoformat(),
                   "videos": all_rows, "problems": all_problems, "errors": errors},
                  open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"wrote {a.json}")
    if a.md:
        path = os.path.join(ROOT, a.md)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        body = markdown(all_rows, all_problems, per_channel)
        if errors:
            body = body.replace("# Audit of every post",
                                "# Audit of every post\n\n> **PARTIAL: "
                                f"{', '.join(errors)} could not be read** — this is not the "
                                "whole library.", 1)
        open(path, "w", encoding="utf-8").write(body)
        print(f"wrote {a.md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
