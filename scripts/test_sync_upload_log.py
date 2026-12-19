#!/usr/bin/env python3
"""The upload log must learn about uploads it did not make.

Measured 2026-12-01: `content/upload_log.json` said dharma had one upload in 24 h
while the channel had four, three of them from another rail. The cap counts this
log, so it could not see a flood. These cases pin the repair.
"""
from __future__ import annotations

import datetime as dt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import sync_upload_log as S  # noqa: E402
import publish_shorts as PS  # noqa: E402

CHECKS: list[bool] = []
NOW = dt.datetime(2026, 12, 1, 12, 0, tzinfo=dt.timezone.utc)


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f" -- {detail}" if detail and not ok else ""))


def main() -> int:
    kept, added = S.merge_stamps(
        ["2026-12-01T02:00:00Z"],
        ["2026-12-01T02:00:00Z", "2026-12-01T09:30:00Z"], now=NOW)
    check("a live upload the log never saw is added", added == ["2026-12-01T09:30:00Z"], str(added))
    check("a stamp already in the log is not duplicated", len(kept) == 2, str(kept))

    kept, added = S.merge_stamps(
        ["2026-12-01T02:00:00Z"], ["2026-12-01T03:00:00Z"], now=NOW)
    check("a live gap never deletes a stamp the log holds",
          "2026-12-01T02:00:00Z" in kept, str(kept))

    kept, _ = S.merge_stamps(["2026-11-20T00:00:00Z"], [], now=NOW)
    check("stamps older than the window are pruned", kept == [], str(kept))

    kept, added = S.merge_stamps([], ["2026-12-01T0g:00:00Z"], now=NOW)
    check("a malformed stamp is ignored, not crashed on", added == [] and kept == [], str(kept))

    # Two clocks write one upload: the rail's note_upload() time and YouTube's
    # publishedAt, about a minute apart (measured 2026-12-14: 07:23:49 + 07:24:51
    # for one dharma Short). Counting both made dharma look like 5 posts in 24 h.
    kept, added = S.merge_stamps(
        ["2026-12-01T07:23:49+00:00"], ["2026-12-01T07:24:51Z"], now=NOW)
    check("the same upload from two clocks is one stamp", len(kept) == 1 and added == [],
          f"kept={kept} added={added}")

    kept, added = S.merge_stamps(
        ["2026-12-01T07:23:49+00:00", "2026-12-01T07:24:51Z"], [], now=NOW)
    check("two clocks already in the log collapse to one", len(kept) == 1, str(kept))

    kept, added = S.merge_stamps(
        ["2026-12-01T07:00:00Z"], ["2026-12-01T09:00:00Z"], now=NOW)
    check("two real posts two hours apart are both counted",
          len(kept) == 2 and added == ["2026-12-01T09:00:00Z"], f"kept={kept} added={added}")

    class FakeYt:
        def __init__(self, mine): self.mine = mine
        def channels(self):
            return self
        def list(self, **kw):
            return self
        def execute(self):
            return {"items": [{"id": self.mine}]}

    try:
        S.check_identity(FakeYt("UCxxxx"), "UCyyyy")
        check("a token for another channel is refused", False, "no refusal raised")
    except SystemExit:
        check("a token for another channel is refused", True)

    S.check_identity(FakeYt("UCyyyy"), "UCyyyy")
    check("the right token passes", True)

    # The cap counts what the log holds; the same stamp under the id and the slug
    # is one upload, and summing two keys counted it twice.
    import json, tempfile
    from datetime import datetime, timedelta, timezone
    # Relative stamps: the window is "the last 24 h", so a hardcoded date makes
    # this check fail by itself the next day (measured 2026-12-02: it went red
    # without a code change, because the seed was 2026-12-01T11:00Z).
    now = datetime.now(timezone.utc)
    stamp = lambda h: (now - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    cid = PS.CHANNELS["dharma"]["channel_id"]
    json.dump({"channels": {cid: [stamp(2)],
                            "dharma": [stamp(2), stamp(1)]}}, tmp)
    tmp.close()
    real = PS.UPLOAD_LOG
    real_seed = PS._seed_ledger
    try:
        PS.UPLOAD_LOG = tmp.name
        PS._seed_ledger = lambda *a, **k: None
        n = PS.uploads_in_last_24h(cid, "content/ch2_shorts.json")
    finally:
        PS.UPLOAD_LOG = real
        PS._seed_ledger = real_seed
        os.unlink(tmp.name)
    check("the cap counts the union across keys, not the sum", n == 2, f"counted {n}")

    # The manifest is the rail's only memory of what went up; measured 2026-12-01 it
    # ended at 2026-11-26 while the channel had four newer uploads, and the four
    # motion stories posted by hand were never in it.
    manifest = {"shorts": {"01": {"video_id": "keepme", "title": "old"}}}
    added = S.reconcile_manifest(manifest, [
        {"video_id": "keepme", "title": "old", "published_at": "2026-11-03T00:00:00Z",
         "seconds": 42},
        {"video_id": "newone", "title": "คืนนี้ลองดื่มน้ำอุ่น #Shorts",
         "published_at": "2026-12-01T07:52:08Z", "seconds": 38},
        # Measured 2026-12-03: this is how 25 long-forms ended up in the Shorts
        # manifests and counted against the daily cap.
        {"video_id": "longform", "title": "ธรรมะก่อนนอน 90 นาที",
         "published_at": "2026-12-01T09:00:00Z", "seconds": 5577},
        {"video_id": "unknown", "title": "no duration", "published_at": "2026-12-01T10:00:00Z"}])
    check("a live upload the manifest never recorded is added", added == ["newone"], str(added))
    check("the known upload is not added twice", len(manifest["shorts"]) == 2,
          str(list(manifest["shorts"])))
    check("the added entry carries the title the channel shows",
          manifest["shorts"]["live-newone"]["title"] == "คืนนี้ลองดื่มน้ำอุ่น #Shorts")
    check("the entry is marked as reconciled, not as ours",
          manifest["shorts"]["live-newone"]["source"] == "live-reconcile")
    check("a long-form is never filed as a Short", "live-longform" not in manifest["shorts"],
          str(list(manifest["shorts"])))
    check("an upload with no duration is left out rather than guessed",
          "live-unknown" not in manifest["shorts"], str(list(manifest["shorts"])))

    # Measured 2026-12-14: the reconcile read the manifest, the publisher recorded the
    # same video under its own key before the write, and the file ended up with the id
    # twice (test_manifest_ids went red). The write must merge into the file on disk.
    import json as _json
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "ch2_shorts.json")
        with open(path, "w", encoding="utf-8") as fh:
            _json.dump({"shorts": {"153": {"video_id": "vmxDVOwWDyk",
                                           "title": "recorded by the publisher",
                                           "posted_at": "2026-12-14T20:00:20Z"}}}, fh)
        S.merge_into_manifest(path, [
            {"video_id": "vmxDVOwWDyk", "title": "same upload, seen live",
             "published_at": "2026-12-14T20:00:12Z", "seconds": 30},
            {"video_id": "brandnew", "title": "new", "published_at": "2026-12-14T21:00:00Z",
             "seconds": 30}])
        got = _json.load(open(path, encoding="utf-8"))["shorts"]
    ids = [v["video_id"] for v in got.values()]
    check("a video the publisher recorded while this ran is not added twice",
          ids.count("vmxDVOwWDyk") == 1, str(list(got)))
    check("the publisher's own record is kept, not overwritten",
          got["153"]["title"] == "recorded by the publisher", str(got.get("153")))
    check("a genuinely new upload is still added", "live-brandnew" in got, str(list(got)))

    # A union merge of two writers left 293 and live-LcUN08utN8Q for the same upload
    # in ch2_shorts.json on 2026-12-18, and test_manifest_ids went red in CI. The
    # sync now drops the second entry and keeps the numbered key the pool indexes by.
    dup = {"shorts": {
        "293": {"video_id": "LcUN08utN8Q", "posted_at": "2026-12-18T10:00:00Z"},
        "live-LcUN08utN8Q": {"video_id": "LcUN08utN8Q", "posted_at": "2026-12-18T10:00:00Z"},
        "294": {"video_id": "other", "posted_at": "2026-12-18T11:00:00Z"}}}
    dropped = S.dedupe(dup)
    check("a second entry for the same upload is dropped", dropped == ["live-LcUN08utN8Q"], str(dropped))
    check("the numbered key survives", "293" in dup["shorts"] and "294" in dup["shorts"], str(list(dup["shorts"])))
    check("a manifest with no duplicate is left alone",
          S.dedupe({"shorts": {"1": {"video_id": "a"}, "2": {"video_id": "b"}}}) == [], "dropped something")

    bad = CHECKS.count(False)
    print(f"\n{len(CHECKS) - bad}/{len(CHECKS)} checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
