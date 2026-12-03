#!/usr/bin/env python3
"""Measure every clip we still have a file for, and remember the numbers.

The files live on Releases. YouTube will not serve them back to this host (measured
2026-12-03: every download returned 403 even over IPv4), so the only clips we can learn
from later are the ones whose file we kept -- which is exactly why the numbers are
written down here the first time they are seen.

    python3 scripts/sense_manifest.py --manifests content/ch2_publish.json --limit 5
    python3 scripts/sense_manifest.py --all

Findings accumulate in content/sense_ledger.jsonl, keyed by manifest key.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sense  # noqa: E402

ROOT = os.path.dirname(HERE)
LEDGER = os.path.join(ROOT, "content", "sense_ledger.jsonl")
HEAD_BYTES = 60_000_000


def already() -> set[str]:
    if not os.path.exists(LEDGER):
        return set()
    return {json.loads(l)["key"] for l in open(LEDGER, encoding="utf-8") if l.strip()}


def fetch_head(url: str, path: str, nbytes: int = HEAD_BYTES) -> int:
    req = urllib.request.Request(url, headers={"Range": f"bytes=0-{nbytes - 1}",
                                               "User-Agent": "content-lab-sense/1.0"})
    with urllib.request.urlopen(req, timeout=600) as src, open(path, "wb") as out:
        while True:
            chunk = src.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    return os.path.getsize(path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifests", nargs="*", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--seconds", type=float, default=30.0)
    a = ap.parse_args()
    files = ([os.path.join(ROOT, m) for m in a.manifests] if a.manifests else
             sorted(glob.glob(os.path.join(ROOT, "content", "ch*_publish.json"))))
    if not a.all and not a.manifests:
        sys.exit("say --all or name the manifests")
    done = already()
    todo = []
    for f in files:
        for v in json.load(open(f, encoding="utf-8")).get("videos", []):
            if v.get("video_url") and v["key"] not in done:
                todo.append((os.path.basename(f), v))
    if a.limit:
        todo = todo[: a.limit]
    print(f"{len(done)} already measured, {len(todo)} to go")
    ok = refused = failed = 0
    for manifest, v in todo:
        key = v["key"]
        tmp = os.path.join(tempfile.gettempdir(), f"sense_{key}.mp4")
        try:
            size = fetch_head(v["video_url"], tmp)
            move = sense.movement(tmp, a.seconds)
            air = sense.dead_air(tmp, a.seconds)
            loud = sense.loudness(tmp, a.seconds)
            state, why = sense.verdict(move, air)
            rec = {"key": key, "manifest": manifest, "video_id": v.get("video_id"),
                   "bytes_sensed": size, "seconds": a.seconds, "movement": move,
                   "dead_air": air, "loudness": loud, "state": state, "why": why}
            with open(LEDGER, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            total = max(1, move.get("frames", 1) - 1)
            still = move.get("still_seconds", 0) / total if "error" not in move else 1.0
            print(f"  {state:8} {key:26} median {move.get('median_diff','-'):>5} "
                  f"still {still:4.0%}  air {air['silent_pct']:4.1f}%  {loud['lufs']} LUFS")
            ok += 1
        except Exception as exc:
            print(f"  FAILED   {key:26} {type(exc).__name__}: {str(exc)[:80]}")
            failed += 1
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    print(f"\nmeasured {ok}, failed {failed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
