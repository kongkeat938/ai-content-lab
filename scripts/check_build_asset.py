#!/usr/bin/env python3
"""A build that reports success and produced nothing is the worst failure we can have.

INC-005 (2026-12-03): a build finished green in two minutes and produced no video. Nothing
raised, because "the job succeeded" was the only thing anyone asked. This asks the file
instead: the asset exists, it is not empty, and it is big enough to be the thing it claims.

    python3 scripts/check_build_asset.py --release night-51244fd43b09-a74f6e
    python3 scripts/check_build_asset.py --release <tag> --min-mb 100
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request

MIN_MB = 10.0


def release_assets(tag: str, token: str, repo: str) -> list[dict]:
    url = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r).get("assets", [])


def judge(assets: list[dict], min_mb: float = MIN_MB) -> tuple[bool, list[str]]:
    """A build counts only if a video asset is uploaded and is not a stub."""
    why = []
    videos = [a for a in assets if a.get("name", "").endswith(".mp4")]
    if not videos:
        why.append("the release holds no .mp4 -- the build reported success and made nothing")
        return False, why
    for a in videos:
        mb = (a.get("size") or 0) / 1e6
        if a.get("state") != "uploaded":
            why.append(f"{a['name']} is {a.get('state')}, not uploaded")
        if mb < min_mb:
            why.append(f"{a['name']} is {mb:.1f} MB, under the {min_mb:.0f} MB floor")
    return (not why), why


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", required=True, help="release tag, e.g. night-<hash>")
    ap.add_argument("--min-mb", type=float, default=MIN_MB)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    a = ap.parse_args()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token or not a.repo:
        print("BLIND: GITHUB_TOKEN and GITHUB_REPOSITORY are required", file=sys.stderr)
        return 2
    assets = release_assets(a.release, token, a.repo)
    ok, why = judge(assets, a.min_mb)
    for w in why:
        print(f"  - {w}")
    print(f"{'OK' if ok else 'EMPTY'} {a.release}: "
          f"{[(x['name'], round((x.get('size') or 0)/1e6, 1)) for x in assets]}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
