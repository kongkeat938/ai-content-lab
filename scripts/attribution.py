#!/usr/bin/env python3
"""The attribution block a published description must carry for its images.

Every image in a spec records its Commons page, licence and author, and CC BY-SA
requires those to reach the viewer: creator, licence, source. The build writes the
same data to <out>.credits.json, so a description and an end card can never disagree
with the spec.

    python3 scripts/attribution.py content/af_longform/ramakien_04/spec.json
"""
from __future__ import annotations

import html
import json
import re
import sys

TAG = re.compile(r"<[^>]+>")
HEADER = ("ภาพทุกภาพมาจาก Wikimedia Commons — เครดิตผู้สร้างและสัญญาอนุญาต "
          "(ชื่อไฟล์ภาพอยู่ในลิงก์ของแต่ละบรรทัด):")


def artist_name(raw: str) -> str:
    """Commons hands back an <a> element; the name is its text, not its markup."""
    if not raw:
        return "ไม่ทราบผู้สร้าง"
    text = html.unescape(TAG.sub("", raw)).strip()
    return text or "ไม่ทราบผู้สร้าง"


def credits_lines(spec: dict) -> list[str]:
    seen, out = set(), []
    for sec in spec.get("sections", []):
        for img in sec.get("images", []):
            page = img.get("page") or ""
            title = img.get("title") or img.get("q") or ""
            if not title or title in seen:
                continue
            seen.add(title)
            # The page URL carries the file name, so repeating the title would only
            # push the last images past YouTube's 5000-character description cap.
            out.append(f"- {artist_name(img.get('artist', ''))} — "
                       f"{img.get('license', '?')} — {page}")
    return out


def credits_block(spec_path: str, max_chars: int = 0) -> str:
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    lines = credits_lines(spec)
    if not lines:
        return ""
    text = HEADER + "\n" + "\n".join(lines)
    if max_chars and len(text) > max_chars:
        kept, used = [], len(HEADER) + 1
        for line in lines:
            if used + len(line) + 1 > max_chars:
                break
            kept.append(line)
            used += len(line) + 1
        text = HEADER + "\n" + "\n".join(kept)
    return text


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        raise SystemExit("usage: attribution.py <spec.json>")
    print(credits_block(argv[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
