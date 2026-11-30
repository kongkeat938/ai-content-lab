#!/usr/bin/env python3
"""One command that proves every channel is usable right now.

The pod has already dropped the token directory twice in a day, and the vault
restore is only worth something if something checks the result. This prints one
row per channel: which account the token really belongs to, whether comment
writes are authorised, and whether the analytics query that the whole
measurement rests on still answers.

    python3 scripts/yt_health.py            # all three channels
    python3 scripts/yt_health.py --restore  # pull missing tokens from the vault first

Exit codes: 0 = every channel identified, comment scope present, analytics
answering. 2 = at least one channel is missing, points at the wrong account, or
cannot be measured -- a channel that cannot be read must never read as healthy.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

CHANNELS = {
    "genx": {"id": "UCI6EfsgM1HNjrYarvigxyrQ", "name": "ตาต้า GenX"},
    "dharma": {"id": "UCM3QO5L_pmj34n1JVlbhh-w", "name": "Farmmer — ธรรมะก่อนนอน"},
    "kongkeat-story": {"id": "UC7gCIu4G_7QCEJ8hJ-34zoQ", "name": "PCSEV"},
}
PROBE_VIDEO = "AAAAAAAAAAA"


def token_path(slug: str) -> str:
    return os.path.expanduser(f"~/.config/content-lab/yt_token_{slug}.json")


def check_channel(slug: str, spec: dict) -> dict:
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    import yt_auth

    row = {"slug": slug, "expected_id": spec["id"], "expected_name": spec["name"],
           "token": os.path.exists(token_path(slug)), "id": "", "title": "",
           "identity": "MISSING", "comments": "?", "analytics": "?"}
    if not row["token"]:
        return row

    yt_auth.TOKEN_PATH = token_path(slug)   # one process, three token files
    creds = yt_auth.load_credentials(spec["id"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    try:
        item = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
    except HttpError as exc:
        row["identity"] = f"BLIND HTTP {exc.resp.status}"
        return row
    row["id"], row["title"] = item["id"], item["snippet"]["title"]
    row["identity"] = "MATCH" if item["id"] == spec["id"] else "WRONG ACCOUNT"

    try:
        yt.commentThreads().insert(
            part="snippet",
            body={"snippet": {"videoId": PROBE_VIDEO,
                              "topLevelComment": {"snippet": {"textOriginal": "probe"}}}}).execute()
        row["comments"] = "accepted (unexpected)"
    except HttpError as exc:
        first = (exc.error_details or [None])[0]
        reason = first.get("reason", "") if isinstance(first, dict) else str(first or "")
        if exc.resp.status == 404:
            row["comments"] = "OK"
        elif exc.resp.status == 403:
            row["comments"] = f"MISSING SCOPE ({reason})"
        else:
            row["comments"] = f"HTTP {exc.resp.status}"

    try:
        yta = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
        yta.reports().query(ids="channel==MINE", startDate="2026-11-01", endDate="2026-11-26",
                            metrics="views", dimensions="insightTrafficSourceType").execute()
        row["analytics"] = "OK"
    except HttpError as exc:
        row["analytics"] = f"FAIL HTTP {exc.resp.status}"
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slug", action="append", choices=list(CHANNELS))
    ap.add_argument("--restore", action="store_true",
                    help="write any missing token from the vault before checking")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    slugs = args.slug or list(CHANNELS)
    if args.restore:
        import subprocess
        for slug in slugs:
            if os.path.exists(token_path(slug)):
                continue
            subprocess.run([sys.executable, os.path.join(HERE, "yt_vault.py"), "get",
                            "--slug", slug, "--out", token_path(slug)],
                           check=False, stdout=subprocess.DEVNULL)

    rows = [check_channel(slug, CHANNELS[slug]) for slug in slugs]
    bad = [r for r in rows
           if r["identity"] != "MATCH" or r["comments"] != "OK" or r["analytics"] != "OK"]

    if args.json:
        print(json.dumps({"rows": rows, "ok": not bad}, ensure_ascii=False, indent=1))
    else:
        print(f"{'slug':15} {'identity':14} {'comments':10} {'analytics':9} title")
        for r in rows:
            print(f"{r['slug']:15} {r['identity']:14} {r['comments']:10} {r['analytics']:9} {r['title'][:34]}")
        print()
        print("all channels healthy" if not bad else
              f"{len(bad)} channel(s) need attention: {', '.join(r['slug'] for r in bad)}")
    return 0 if not bad else 2


if __name__ == "__main__":
    sys.exit(main())
