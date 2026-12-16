#!/usr/bin/env python3
"""The unlist queue must never spend a unit twice, and must stop when the quota does.

    python3 scripts/test_unlist_queue.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import unlist_queue as Q  # noqa: E402


def check(label: str, cond: bool, detail: str = "") -> None:
    print(("ok   " if cond else "FAIL ") + label + ("" if cond else f"  [{detail}]"))
    if not cond:
        raise SystemExit(1)


class Result:
    def __init__(self, code: int) -> None:
        self.returncode = code


def main() -> int:
    calls = []

    def run(cmd, cwd=None):
        calls.append(cmd)
        return Result(0)

    data = {"items": [{"slug": "kongkeat", "video_id": "A"},
                      {"slug": "kongkeat", "video_id": "B"},
                      {"slug": "kongkeat", "video_id": "C", "done_at": "2026-12-01T00:00:00Z"}]}
    done, failed = Q.drain(data, run=run)
    check("a done item is never re-sent", done == 2 and failed == 0 and len(calls) == 2,
          f"{done} {failed} {len(calls)}")
    check("every pending item is marked with a time",
          all(i.get("done_at") for i in data["items"]), str(data))
    check("the owner is the one that changes privacy",
          all("check_duplicates.py" in c[1] for c in calls), str(calls[0]))

    calls.clear()

    def denied(cmd, cwd=None):
        calls.append(cmd)
        return Result(1)

    data2 = {"items": [{"slug": "kongkeat", "video_id": "A"}, {"slug": "kongkeat", "video_id": "B"}]}
    done, failed = Q.drain(data2, run=denied)
    check("the first failure stops the queue (a 403 would fail every call)",
          failed == 1 and done == 0 and len(calls) == 1, f"{done} {failed} {len(calls)}")
    check("a failed item keeps an error and no done time",
          "last_error" in data2["items"][0] and "done_at" not in data2["items"][0], str(data2))

    import json, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "content"))
        with open(os.path.join(tmp, "content", "ch4_publish.json"), "w", encoding="utf-8") as fh:
            json.dump({"videos": [{"video_id": "A", "state": "published"}]}, fh)
        ok = Q.mark_manifest({"slug": "kongkeat", "video_id": "A", "done_at": "t",
                              "reason": "r"}, root=tmp)
        after = json.load(open(os.path.join(tmp, "content", "ch4_publish.json"), encoding="utf-8"))
        check("the manifest stops calling an unlisted video published",
              ok and after["videos"][0]["state"] == "unlisted", str(after))

    calls.clear()
    data3 = {"items": [{"slug": "kongkeat", "video_id": "A"}]}
    done, failed = Q.drain(data3, run=run, dry_run=True)
    check("a dry run sends nothing", done == 0 and failed == 0 and not calls, str(calls))
    print("PASS test_unlist_queue")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
