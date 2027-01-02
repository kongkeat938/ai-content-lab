"""Download the Shorts that are already on the channel, so a compilation can be cut from them.

A Short is built on a runner, uploaded, and the mp4 is gone with the runner -- the repo keeps
the ledger entry, not the file. So the loop K asked for (2026-12-28: Short daily -> compile into
a long-form -> repeat) needs one honest step back: pull our own published Shorts down again.

yt-dlp is refused from the pod (403) but works from a runner, which is where the compilation is
rendered anyway. Spent Shorts (already used by a compilation) are never fetched twice.

Usage:
    python3 scripts/fetch_published_shorts.py --channel genx --limit 8 --out work/ch1_shorts
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLAYER_CLIENTS = ("tv", "android_vr", "web_safari", "web")
LEDGERS = {"genx": ("ch1", "content/ch1_shorts.json"),
           "dharma": ("ch2", "content/ch2_shorts.json"),
           "pcsev": ("ch4", "content/ch4_shorts.json")}


def candidates(channel: str, ledger_path: str | None, comp_path: str | None,
               limit: int) -> list[dict]:
    _, default_ledger = LEDGERS[channel]
    with open(ledger_path or os.path.join(ROOT, default_ledger), encoding="utf-8") as fh:
        shorts = json.load(fh)["shorts"]
    spent: set[str] = set()
    path = comp_path or os.path.join(ROOT, f"content/{LEDGERS[channel][0]}_compilations.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for c in json.load(fh).get("compilations", []):
                spent.update(str(x) for x in c.get("shorts", []))
    rows = [v for v in shorts.values()
            if v.get("video_id") and v["video_id"] not in spent]
    rows.sort(key=lambda v: v.get("posted_at", ""), reverse=True)
    return rows[:limit]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True, choices=sorted(LEDGERS))
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ledger", default=None)
    ap.add_argument("--compilations", default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    rows = candidates(a.channel, a.ledger, a.compilations, a.limit)
    if not rows:
        print("REFUSE: no unspent Short on the ledger", file=sys.stderr)
        return 1
    if a.dry_run:
        print("\n".join(f"{r['video_id']}\t{r.get('title', '')}" for r in rows))
        return 0

    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        print("BLIND: yt-dlp not installed", file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)
    got = 0
    for r in rows:
        dest = os.path.join(a.out, f"{r['video_id']}.mp4")
        if os.path.exists(dest):
            got += 1
            continue
        # A datacentre IP gets "Sign in to confirm you're not a bot" on the default client
        # (measured on a GitHub runner 2026-12-28); the TV/Android clients are served without
        # that challenge, so they are tried in order before giving up on the Short.
        err = "no attempt"
        for client in PLAYER_CLIENTS:
            proc = subprocess.run([ytdlp, "-q", "--no-warnings",
                                   "--extractor-args", f"youtube:player_client={client}",
                                   "-f", "bv*[height<=1920]+ba/b", "-o", dest, r["url"]],
                                  capture_output=True, text=True)
            if proc.returncode == 0 and os.path.exists(dest):
                break
            err = (proc.stderr.strip().splitlines() or ["?"])[-1]
        if not os.path.exists(dest):
            print(f"SKIP {r['video_id']}: {err}", file=sys.stderr)
    got = sum(1 for r in rows if os.path.exists(os.path.join(a.out, f"{r['video_id']}.mp4")))
    print(f"fetched {got}/{len(rows)} Short(s) into {a.out}")
    return 0 if got else 2


if __name__ == "__main__":
    raise SystemExit(main())
