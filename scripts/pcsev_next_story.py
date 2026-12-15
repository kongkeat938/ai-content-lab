#!/usr/bin/env python3
"""Print the next mural story that has no manifest entry yet.

Line 1 is the spec path, line 2 the title, so the workflow can set SPEC and TITLE.
Exit 1 when the queue is empty: the schedule must go red rather than quietly build
the retired science sets (K 2026-12-14 retired that theme).
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    with open(os.path.join(ROOT, "content/ch4_publish.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    done = {v.get("content") for v in manifest.get("videos", []) if v.get("content")}
    for spec in sorted(glob.glob(os.path.join(ROOT, "content/af_longform/*/spec.json"))):
        rel = os.path.relpath(spec, ROOT)
        if os.path.dirname(rel) in done:
            continue
        with open(spec, encoding="utf-8") as fh:
            title = json.load(fh)["title"]
        print(rel)
        print(title)
        return 0
    print("no mural story queued: write content/af_longform/<episode>/spec.json",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
