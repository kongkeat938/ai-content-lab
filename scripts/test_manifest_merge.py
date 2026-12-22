#!/usr/bin/env python3
"""A stale writer must not undo an upload, and one update must pay for two fixes.

Two rules, both learned on 2026-12-22:

1. `publish_batch.save()` writes the whole manifest. A run that held an older copy
   wrote `held_unwatched` over an entry the rail had already published, so the file
   said "ready" for a public video and the next tick would have uploaded it twice.
   `published` is terminal and a `video_id` is never dropped.

2. `videos.update` costs 50 units whether it carries one part or two, and the label
   debt and the language debt sit on the same videos. One call must carry both.

    python3 scripts/test_manifest_merge.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ai_label  # noqa: E402
import fix_language  # noqa: E402
import publish_batch  # noqa: E402

fails = []


def check(ok: bool, what: str) -> None:
    if ok:
        print(f"ok   {what}")
    else:
        print(f"FAIL {what}")
        fails.append(what)


def main() -> int:
    live = {"videos": [{"key": "a", "state": "published", "video_id": "X",
                        "posted_at": "2026-12-22T14:11:29Z"}]}

    stale = {"videos": [{"key": "a", "state": "held_unwatched"}]}
    out = publish_batch.merge(live, stale)["videos"][0]
    check(out["state"] == "published", "a stale write cannot unpublish a published entry")
    check(out["video_id"] == "X", "a stale write cannot drop the video_id")
    check(out.get("posted_at") == "2026-12-22T14:11:29Z", "the upload's stamp survives")

    fresh = {"videos": [{"key": "a", "state": "published", "video_id": "X"}]}
    check(publish_batch.merge(live, fresh)["videos"][0]["video_id"] == "X",
          "a writer that agrees changes nothing")

    upload = {"videos": [{"key": "b", "state": "ready"}]}
    publish_batch.merge(live, upload)
    check(upload["videos"][0]["state"] == "ready", "a new entry is left alone")

    # The upload itself: ready -> published with the id it just received.
    ready = {"videos": [{"key": "c", "state": "ready"}]}
    done = {"videos": [{"key": "c", "state": "published", "video_id": "Y"}]}
    check(publish_batch.merge(ready, done)["videos"][0]["video_id"] == "Y",
          "the upload's own result is applied")

    src = open(os.path.join(HERE, "publish_batch.py"), encoding="utf-8").read()
    check("man = merge(current, man)" in src, "save() merges before it writes")

    # save() must not reformat a manifest that uses one-space indentation.
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "m.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(live, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        publish_batch.save({"videos": [{"key": "a", "state": "held_unwatched"}]}, path)
        text = open(path, encoding="utf-8").read()
        doc = json.loads(text)
        check(doc["videos"][0]["state"] == "published", "save() keeps the published state")
        check(text.startswith('{\n "videos"'), "save() keeps the file's own indentation")

    # One update pays for both fixes.
    check(ai_label.parts_for(True, True) == "status,snippet",
          "the label and the Thai audio go in one update")
    check(ai_label.parts_for(False, False) == "status",
          "a plain label run asks for status only")
    check(fix_language.needs_fix({"defaultAudioLanguage": "en-US"}),
          "an English audio declaration is a fix")
    check(not fix_language.needs_fix({"defaultAudioLanguage": "th"}),
          "Thai audio needs no fix")
    body = fix_language.body({"title": "t", "defaultAudioLanguage": "en-US",
                              "description": "d"})
    check(body["defaultAudioLanguage"] == "th" and body["title"] == "t"
          and body["description"] == "d",
          "the snippet write-back keeps the fields it read")

    print(("PASS: " if not fails else "FAILED: ") + f"{len(fails)} problem(s)")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
