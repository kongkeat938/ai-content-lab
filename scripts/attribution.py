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
    text = html.unescape(TAG.sub("", raw))
    # One scraper stored a value cut at 80 characters, mid-tag, so there is no closing
    # '>' and TAG cannot match: the markup reached the description and YouTube answered
    # HTTP 400 "invalid video description" for any '<' or '>' in snippet.description
    # (ramakien_10, 2026-12-22). Everything from an unterminated '<' is markup, not a name.
    cut = text.find("<")
    if cut != -1:
        text = text[:cut]
    text = text.replace("<", "").replace(">", "").strip()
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
    """The block as it goes into a description: author and licence once, then every file.

    One line per image cost ~140 characters, so a 31-image episode ran past the 3,600 the
    caller allows and the last four images were dropped in silence -- CC BY attribution that
    names neither author nor source is not attribution. Grouping by author puts the author and
    licence once and each file's URL on its own line, which fits 31 images in ~2,800.
    """
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    lines = credits_lines(spec)
    if not lines:
        return ""
    groups: dict[tuple[str, str], list[str]] = {}
    for sec in spec.get("sections", []):
        for img in sec.get("images", []):
            page = img.get("page") or ""
            if not page:
                continue
            key = (artist_name(img.get("artist", "")), img.get("license", "?"))
            bucket = groups.setdefault(key, [])
            if page not in bucket:
                bucket.append(page)
    blocks = []
    for (artist, lic), pages in groups.items():
        head = f"- {artist} — {lic} — {len(pages)} ภาพ"
        blocks.append(head + "\n" + "\n".join(pages))
    text = HEADER + "\n\n" + "\n\n".join(blocks)
    if max_chars and len(text) > max_chars and len(HEADER) + 2 > max_chars:
        print(f"WARNING: a {max_chars}-character budget cannot hold the credit header",
              file=sys.stderr)
        return ""
    if max_chars and len(text) > max_chars:
        short = text.replace("https://commons.wikimedia.org/wiki/", "commons:")
        if len(short) <= max_chars:
            return short
        kept, used = [], len(HEADER) + 2
        for block in blocks:
            if used + len(block) + 2 > max_chars:
                break
            kept.append(block)
            used += len(block) + 2
        missing = sum(b.count("\n") for b in blocks[len(kept):])
        print(f"WARNING: {missing} image credits do not fit in {max_chars} characters",
              file=sys.stderr)
        if not kept:
            return ""
        text = HEADER + "\n\n" + "\n\n".join(kept)
    return text


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        raise SystemExit("usage: attribution.py <spec.json>")
    print(credits_block(argv[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
