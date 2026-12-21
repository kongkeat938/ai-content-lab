#!/usr/bin/env python3
"""Guard for fix_language.py: the write must keep every field and force Thai."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fix_language as F  # noqa: E402

fails = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{' -- ' + detail if detail and not ok else ''}")
    if not ok:
        fails.append(name)


SNIP = {"title": "ธรรมะก่อนนอน", "description": "ฟังเสียงบรรยาย", "tags": ["ธรรมะ"],
        "categoryId": "22", "defaultLanguage": "en-US", "defaultAudioLanguage": "en-US",
        "publishedAt": "2026-12-01T00:00:00Z", "channelId": "UC1", "thumbnails": {}}

print("fix_language guard")
check("a post declared en-US needs the fix", F.needs_fix(SNIP))
check("a post already th does not",
      not F.needs_fix({"defaultLanguage": "th", "defaultAudioLanguage": "th"}))
check("a post with no language at all needs the fix", F.needs_fix({}))

b = F.body(SNIP)
check("the body forces Thai audio", b["defaultAudioLanguage"] == "th", str(b))
check("the body forces Thai language", b["defaultLanguage"] == "th")
for k in ("title", "description", "tags", "categoryId"):
    check(f"the body keeps {k}", b.get(k) == SNIP[k], repr(b.get(k)))
for k in ("publishedAt", "channelId", "thumbnails"):
    check(f"the body drops read-only {k}", k not in b)

check("the ledger round-trips",
      F.load_ledger().get("fixed") is not None and isinstance(F.load_ledger()["fixed"], dict))
print(f"\n{'FAILED' if fails else 'PASSED'} ({len(fails)} failures)")
raise SystemExit(1 if fails else 0)
