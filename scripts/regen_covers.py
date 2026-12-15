#!/usr/bin/env python3
"""Rebuild the cover of every published story episode from its own mural.

K 2026-12-15: the channel grid showed the same stock photo on nine videos, because
no rail passed --image and cover_source() fell back to DEFAULT_IMAGE. Story episodes
have their own art, so the fix is to build the cover from it and let
set_thumbnails.py push the result through the API.

    python3 scripts/regen_covers.py            # rebuild every story cover
    python3 scripts/regen_covers.py --dry-run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import add_release_to_manifest as arm  # noqa: E402

MANIFEST = os.path.join(ROOT, "content/ch4_publish.json")


def same_bytes(a: str, b: str) -> bool:
    if not (os.path.exists(a) and os.path.exists(b)):
        return False
    return hashlib.md5(open(a, "rb").read()).digest() == hashlib.md5(open(b, "rb").read()).digest()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=MANIFEST)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--legacy", action="store_true",
                    help="also rebuild covers for entries with no spec.json (seeded art)")
    args = ap.parse_args(argv)

    with open(args.manifest, encoding="utf-8") as fh:
        man = json.load(fh)
    changed = 0
    for v in man.get("videos", []):
        content = v.get("content", "")
        spec = os.path.join(ROOT, content, "spec.json")
        if not content or not os.path.exists(spec):
            if args.legacy and v.get("state") == "published":
                if args.dry_run:
                    print(f"  {v['key']}: would rebuild as seeded art")
                    continue
                target = os.path.join(ROOT, "assets/branding/thumbs", f"{v['key']}.jpg")
                path = arm.legacy_cover(v["key"], v["title"], "work/covers")
                built = os.path.join(ROOT, path)
                if not same_bytes(built, target):
                    os.replace(built, target)
                    v["thumbnail"] = os.path.relpath(target, ROOT)
                    v["thumbnail_set"] = False
                    changed += 1
                    print(f"  {v['key']}: rebuilt")
                else:
                    os.remove(built)
                    print(f"  {v['key']}: unchanged")
            continue
        src = arm.cover_from_spec(spec, v["key"])
        if not src:
            print(f"  {v['key']}: no source image, skipped")
            continue
        if args.dry_run:
            print(f"  {v['key']}: would rebuild from {src}")
            continue
        target = os.path.join(ROOT, "assets/branding/thumbs", f"{v['key']}.jpg")
        tmp = os.path.join(ROOT, "work", "covers", f"{v['key']}.new.jpg")
        path = arm.story_cover(v["key"], v["title"], src, "work/covers")
        built = os.path.join(ROOT, path) if path else ""
        if built and os.path.abspath(built) != os.path.abspath(target):
            os.replace(built, tmp)
            built = tmp
        if built and not same_bytes(built, target):
            os.replace(built, target)
            v["thumbnail"] = os.path.relpath(target, ROOT)
            v["thumbnail_set"] = False
            changed += 1
            print(f"  {v['key']}: rebuilt")
        else:
            if built and os.path.exists(built):
                os.remove(built)
            print(f"  {v['key']}: unchanged")

    if not args.dry_run and changed:
        with open(args.manifest, "w", encoding="utf-8") as fh:
            json.dump(man, fh, ensure_ascii=False, indent=1)
    print(f"rebuilt {changed} cover(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
