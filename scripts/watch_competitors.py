#!/usr/bin/env python3
"""Watch the videos that win in our niches, and write down what they do.

The point is not admiration: it is to find the moves that repeat across winners, so our
own builder can try them and the experiment ledger can say whether they worked.

    python3 scripts/watch_competitors.py --niche dharma --top 5
    python3 scripts/watch_competitors.py --niche genx --top 3 --dry-run

Findings accumulate in content/competitor_watch.jsonl; a video already watched is not
paid for twice.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analytics as A  # noqa: E402
import perceive  # noqa: E402

LEDGER = os.path.join(os.path.dirname(HERE), "content", "competitor_watch.jsonl")

NICHES = {
    "dharma": ["ธรรมะก่อนนอน หลับลึก", "ฟังธรรมะ นอนหลับ", "ปล่อยวาง ความเครียด ธรรมะ"],
    "genx": ["แรงบันดาลใจ ทำงาน", "พัฒนาตัวเอง ทุกวัน", "วินัย ชีวิต เปลี่ยน"],
}


def token_for(channel: str) -> str:
    env, _cid = A.CHANNELS[channel]
    refresh = os.environ.get(env)
    if not refresh:
        raise SystemExit(f"BLIND: no {env}")
    cid, sec = A._client()
    body = urllib.parse.urlencode({"client_id": cid, "client_secret": sec,
                                   "refresh_token": refresh,
                                   "grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen(
        urllib.request.Request("https://oauth2.googleapis.com/token", data=body)))["access_token"]


def search(token: str, query: str, n: int) -> list[dict]:
    q = urllib.parse.urlencode({"part": "snippet", "q": query, "type": "video",
                                "maxResults": n, "order": "viewCount",
                                "regionCode": "TH", "relevanceLanguage": "th"})
    d = json.load(urllib.request.urlopen(urllib.request.Request(
        "https://www.googleapis.com/youtube/v3/search?" + q,
        headers={"Authorization": "Bearer " + token})))
    return [{"id": it["id"]["videoId"], "title": it["snippet"]["title"],
             "channel": it["snippet"]["channelTitle"],
             "published": it["snippet"]["publishedAt"][:10]} for it in d.get("items", [])]


def seen() -> set[str]:
    if not os.path.exists(LEDGER):
        return set()
    return {json.loads(l)["id"] for l in open(LEDGER, encoding="utf-8") if l.strip()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--niche", choices=list(NICHES), default="dharma")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--channel", default="genx", help="which channel's token to search with")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    token = token_for(a.channel)
    done = seen()
    found: dict[str, dict] = {}
    for q in NICHES[a.niche]:
        for v in search(token, q, a.top):
            found.setdefault(v["id"], v)
    todo = [v for v in found.values() if v["id"] not in done][: a.top]
    print(f"{len(found)} candidates, {len(done)} already watched, watching {len(todo)}")
    for v in found.values():
        if v["id"] in done:
            print(f"  skip {v['id']} (watched) {v['title'][:50]}")
    for v in todo:
        print(f"\n--- {v['channel']}: {v['title'][:70]}")
        if a.dry_run:
            print(f"    would watch https://youtu.be/{v['id']}")
            continue
        try:
            r = perceive.ask(f"https://www.youtube.com/watch?v={v['id']}", perceive.MODEL)
        except SystemExit as exc:
            msg = str(exc)
            print(f"    could not watch: {msg[:160]}")
            # A long video costs a lot of quota: measured 2026-12-03, two 30-90 minute
            # videos exhausted the free tier and every later call returned 429. Stop
            # cleanly instead of burning the rest of the list against a wall.
            if "429" in msg or "503" in msg:
                print("    quota/availability wall -- stopping; the rest will be watched "
                      "on the next run (already-watched ids are skipped)")
                break
            continue
        state, why = perceive.verdict(r)
        rec = {**v, "niche": a.niche, "state": state, "why": why, "report": r}
        with open(LEDGER, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"    {state} {r.get('score_0_10')}/10 | voice={r.get('voices')} "
              f"pace={r.get('pacing')} air={r.get('dead_air')}")
        print(f"    opening: {str(r.get('opening_line',''))[:80]}")
        print(f"    screen : {str(r.get('on_screen_first_10s',''))[:80]}")
        print(f"    weakness: {str(r.get('first_weakness',''))[:80]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
