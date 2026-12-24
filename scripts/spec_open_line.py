#!/usr/bin/env python3
"""The opening line and the subtitle of an episode, read from its own spec.

The explainer builder takes its hook from the spec's first section, so the shipped
video is on-topic. The fallback builder (build_night.py, used when a dispatch asks
for the 3d engine or when no spec is present) was handed a hardcoded science hook
-- "ทุกปัญหามีหลักการที่พิสูจน์ได้ มาฝึกแก้ปัญหาด้วยการทดลองง่าย ๆ ที่บ้าน" -- left
over from the retired science theme. On a Ramakien mural episode that opening
promises experiments at home, which is the "picture does not match the narration"
defect the publish reviewer blocks.

So both builders read the same source: section 1 of the spec for the hook, the
spec title for the subtitle.

    python3 scripts/spec_open_line.py --spec content/af_longform/ramakien_14/spec.json --field hook
    python3 scripts/spec_open_line.py --spec ... --field subtitle
"""
from __future__ import annotations

import argparse
import json
import sys

HOOK_LIMIT = 261  # qa_gate allows 30 s at the slowest measured pace (8.7 chars/s)


def open_line(spec: dict, field: str) -> str:
    if field == "subtitle":
        return (spec.get("title") or "").strip()
    sections = spec.get("sections") or []
    text = (sections[0].get("text") if sections else "") or ""
    text = " ".join(text.split())
    if len(text) <= HOOK_LIMIT:
        return text
    cut = text[:HOOK_LIMIT]
    stop = max(cut.rfind(" "), cut.rfind("."), cut.rfind("?"))
    return (cut[:stop] if stop > 0 else cut).strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--field", choices=("hook", "subtitle"), default="hook")
    args = ap.parse_args(argv)
    try:
        spec = json.load(open(args.spec, encoding="utf-8"))
    except (OSError, ValueError):
        return 0  # no spec: print nothing, so the caller can omit the flag
    print(open_line(spec, args.field))
    return 0


if __name__ == "__main__":
    sys.exit(main())
