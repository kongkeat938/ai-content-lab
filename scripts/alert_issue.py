#!/usr/bin/env python3
"""Open an alert issue on failure, and close it again when the rail recovers.

Measured 2026-12-14: 30 alert issues were open, the oldest from 2026-12-12. Every one
of them had a cause that was already fixed, so the tracker read "30 problems" while
the rails were healthy -- and an alert channel that is always red stops being an
alert. The failure step only ever created; nothing ever closed.

    python3 scripts/alert_issue.py --title "genx-longform run failed" --body "..."
    python3 scripts/alert_issue.py --title "genx-longform run failed" --close
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "kongkeat938/ai-content-lab")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""


def _api(path: str, method: str = "GET", body: dict | None = None) -> dict | list:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        "https://api.github.com/repos/" + REPO + path, data=data, method=method,
        headers={"Authorization": "Bearer " + TOKEN,
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def matches(title: str, target: str) -> bool:
    """Exact title, ignoring case and surrounding space.

    A substring test would close "night-compilation run failed" when the genx rail
    recovers, so the comparison is exact on the normalised string.
    """
    return " ".join(str(title).split()).lower() == " ".join(str(target).split()).lower()


def open_issues(title: str) -> list[int]:
    out, page = [], 1
    while page <= 5:
        batch = _api(f"/issues?state=open&per_page=100&page={page}")
        if not isinstance(batch, list) or not batch:
            break
        out += [i["number"] for i in batch
                if "pull_request" not in i and matches(i.get("title", ""), title)]
        page += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--title", required=True)
    ap.add_argument("--body", default="")
    ap.add_argument("--close", action="store_true",
                    help="close every open issue with this exact title")
    a = ap.parse_args()
    if not TOKEN:
        print("BLIND: no GITHUB_TOKEN -- cannot touch issues", file=sys.stderr)
        return 2
    try:
        if a.close:
            nums = open_issues(a.title)
            for n in nums:
                _api(f"/issues/{n}/comments", "POST",
                     {"body": f"Closed automatically: the rail recovered "
                              f"({a.body or 'the latest run succeeded'})."})
                _api(f"/issues/{n}", "PATCH", {"state": "closed"})
                print(f"closed #{n} {a.title}")
            if not nums:
                print(f"no open issue titled {a.title!r}")
            return 0
        existing = open_issues(a.title)
        if existing:
            print(f"already open: #{existing[0]} -- not opening a second one")
            return 0
        d = _api("/issues", "POST", {"title": a.title, "body": a.body})
        print(f"opened #{d.get('number')} {a.title}")
        return 0
    except urllib.error.HTTPError as exc:
        print(f"issue API {exc.code}: {exc.read().decode()[:200]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
