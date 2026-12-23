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

    # A dead channel must not stop the others: each channel is its own 10,000 units.
    # Measured 2026-12-23: ch4's 403 ended the whole run after 8 labels while ch1/ch2/
    # ch3 still had quota, so the 219-clip debt on dharma never moved.
    class Req:
        def __init__(self, kind, vid=None, body=None):
            self.kind, self.vid, self.body = kind, vid, body

    class Videos:
        def list(self, part=None, id=None):
            return Req("list", id)

        def update(self, part=None, body=None):
            return Req("update", body["id"], body)

    class Yt:
        def videos(self):
            return Videos()

    def fake_call(req, tries=6, delay=2.0):
        if req.kind == "list":
            if req.vid.startswith("dead"):
                raise Exception("HttpError 403 quotaExceeded")
            return {"items": [{"status": {"privacyStatus": "public"}, "snippet": {}}]}
        return {"status": {"containsSyntheticMedia": True}}

    real_call, real_save = ai_label.call, ai_label.save_ledger
    ai_label.call = fake_call
    ai_label.save_ledger = lambda doc, path=None: None
    try:
        owners = {"ok1": ("ch1", "ID1", Yt()), "dead1": ("ch2", "ID2", Yt()),
                  "ok2": ("ch3", "ID3", Yt()), "dead2": ("ch2", "ID2", Yt()),
                  "ok3": ("ch1", "ID1", Yt())}
        ledger = {"labelled": {}}
        stats = ai_label.run_plan(list(owners), owners, ledger)
        check("a dead channel is dropped, not fatal", stats["dead"] == ["ch2"], str(stats))
        check("the live channels still get labelled",
              sorted(ledger["labelled"]) == ["ok1", "ok2", "ok3"], str(list(ledger["labelled"])))
        check("nothing is spent twice on the dead channel", stats["spent"] == 3, str(stats))

        # every channel out of quota: stop cleanly, do not loop forever
        owners2 = {"dead1": ("ch2", "ID2", Yt()), "dead2": ("ch2", "ID2", Yt())}
        led2 = {"labelled": {}}
        stats2 = ai_label.run_plan(list(owners2), owners2, led2)
        check("all channels dead = a clean stop", stats2 == {"spent": 0, "skipped": 0,
                                                             "dead": ["ch2"]}, str(stats2))
    finally:
        ai_label.call, ai_label.save_ledger = real_call, real_save

    # The label pass must leave the channel's own publishing quota alone: on
    # 2026-12-22 a 6,000-unit label run left dharma with nothing, the next Short went
    # BLIND on a 403, and it read like a broken rail. The estimate comes from our own
    # ledgers, so it needs no API call.
    with tempfile.TemporaryDirectory() as td:
        man = os.path.join(td, "ch2_shorts.json")
        with open(man, "w", encoding="utf-8") as fh:
            json.dump({"shorts": {
                "1": {"video_id": "a", "posted_at": "2026-12-23T08:00:00Z"},
                "2": {"video_id": "b", "posted_at": "2026-12-23T09:00:00Z"},
                "3": {"video_id": "c", "posted_at": "2026-12-22T09:00:00Z"}}}, fh)
        led = {"labelled": {f"v{i}": {"at": "2026-12-23T10:00:00Z", "channel": "CH"}
                            for i in range(10)}}
        led["labelled"]["old"] = {"at": "2026-12-22T10:00:00Z", "channel": "CH"}
        used = ai_label.spent_today("CH", man, led, None, "2026-12-23")
        check("today's spend counts today's uploads and labels only",
              used == 2 * ai_label.UPLOAD_COST + 10 * ai_label.UPDATE_COST, str(used))
        check("another channel's labels are not charged here",
              ai_label.spent_today("OTHER", None, led, None, "2026-12-23") == 0)
        room = ai_label.DAY_CAP - ai_label.PUBLISH_RESERVE
        check("publishing keeps 2 uploads of the day",
              ai_label.PUBLISH_RESERVE >= 2 * ai_label.UPLOAD_COST, str(room))

    # A channel pre-excluded for quota is never touched, even if it has work queued.
    owners3 = {"ok1": ("ch1", "ID1", Yt()), "skipme": ("ch2", "ID2", Yt())}
    led3 = {"labelled": {}}
    ai_label.call = lambda req, tries=6, delay=2.0: (
        {"items": [{"status": {}, "snippet": {}}]} if req.kind == "list"
        else {"status": {"containsSyntheticMedia": True}})
    ai_label.save_ledger = lambda doc, path=None: None
    try:
        st3 = ai_label.run_plan(list(owners3), owners3, led3, skip={"ch2"})
        check("a channel held back for publishing is skipped",
              list(led3["labelled"]) == ["ok1"], str(list(led3["labelled"])))
        check("the skip is reported", "ch2" in st3["dead"], str(st3))
    finally:
        ai_label.call, ai_label.save_ledger = real_call, real_save

    print("FAILED" if fails else "PASSED", f"({fails} failures)")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
