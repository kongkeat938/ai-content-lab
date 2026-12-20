#!/usr/bin/env python3
"""Guards for the AI (Altered or Synthetic) disclosure backfill.

The flag is write-only, so a wrong `status_body` either loses a setting (privacy!)
or is rejected. These checks fail on both, and they fail if the ledger forgets an
id -- which would spend 50 quota units twice on the same clip.

    python3 scripts/test_ai_label.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai_label  # noqa: E402

fails = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global fails
    if ok:
        print(f"  ok   {name}" + (f" -- {detail}" if detail else ""))
    else:
        fails += 1
        print(f"  FAIL {name}" + (f" -- {detail}" if detail else ""))


def main() -> int:
    live = {"uploadStatus": "processed", "privacyStatus": "unlisted",
            "license": "youtube", "embeddable": False,
            "publicStatsViewable": False, "madeForKids": False,
            "selfDeclaredMadeForKids": False, "publishAt": "2026-12-20T00:30:00Z"}
    body = ai_label.status_body("abc", live)
    st = body["status"]
    check("id is sent", body["id"] == "abc")
    check("flag is set", st.get("containsSyntheticMedia") is True)
    check("privacy survives", st.get("privacyStatus") == "unlisted", str(st.get("privacyStatus")))
    check("embeddable survives", st.get("embeddable") is False)
    check("stats visibility survives", st.get("publicStatsViewable") is False)
    check("publishAt survives", st.get("publishAt") == "2026-12-20T00:30:00Z")
    check("read-only uploadStatus dropped", "uploadStatus" not in st)
    check("read-only madeForKids dropped", "madeForKids" not in st)

    check("pending skips a labelled id",
          ai_label.pending(["a", "b"], {"labelled": {"a": {}}}) == ["b"])
    check("pending keeps order",
          ai_label.pending(["c", "b", "a"], {"labelled": {}}) == ["c", "b", "a"])

    check("interleave takes one per channel in turn",
          ai_label.interleave([["a1", "a2", "a3"], ["b1"], ["c1", "c2"]])
          == ["a1", "b1", "c1", "a2", "c2", "a3"])
    check("interleave survives an empty channel",
          ai_label.interleave([[], ["b1"]]) == ["b1"])

    check("quota error is recognised",
          ai_label.is_quota_error(Exception("HttpError 403 quotaExceeded")))
    check("a plain refusal is not a quota error",
          not ai_label.is_quota_error(Exception("HttpError 400 videoNotFound")))

    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "led.json")
        doc = ai_label.load_ledger(path)
        check("a missing ledger starts empty", doc == {"labelled": {}})
        doc["labelled"]["x"] = {"at": "now"}
        ai_label.save_ledger(doc, path)
        again = ai_label.load_ledger(path)
        check("the ledger round-trips", again["labelled"] == {"x": {"at": "now"}},
              json.dumps(again)[:60])

    print("FAILED" if fails else "PASSED", f"({fails} failures)")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
