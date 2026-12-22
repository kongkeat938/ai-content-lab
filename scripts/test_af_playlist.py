#!/usr/bin/env python3
"""A live mural episode that is not in the series playlist FAILS this gate.

The bug this catches, measured 2026-12-22: eight live ramakien episodes all
carried `playlist: PLU4aztRNvt28` -- the retired science playlist -- because the
channel config kept its science defaults after K changed the channel to mural
stories (2026-12-14). Nothing complained: the manifest looked complete, the
videos were public, and the only symptom was a funnel that pointed at the wrong
audience.

The rules are proved on fixtures (so they can fail) and then applied to the real
manifest and ledger (so the repo cannot drift).

    python3 scripts/test_af_playlist.py      # exit 0 = every live episode is in the series playlist
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import af_playlist as ap  # noqa: E402

fails = 0


def check(name: str, ok: bool) -> None:
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {name}")
    if not ok:
        fails += 1


def entry(key: str, state: str = "published", content: str = "content/af_longform/ramakien_01",
          playlist: str = "PLSCIENCE", added: bool = True, vid: str = "v1") -> dict:
    return {"key": key, "state": state, "content": content, "playlist": playlist,
            "playlist_added": added, "video_id": vid}


def main() -> int:
    ledger = {"channels": {ap.SERIES_KEY: {ap.SERIES: {"id": "PLMURAL"}}}}

    # 1. The rules must be able to fail.
    man = {"videos": [entry("a"), entry("b", added=False),
                      entry("held", state="held"), entry("blocked", state="blocked"),
                      entry("short", content="content/ch4_shorts/01"),
                      entry("noid", vid="")]}
    state = ap.plan(man, ledger)
    check("a live episode on another playlist is retargeted", state["retarget"] == ["a", "b"])
    check("a held clip is not counted", "held" not in state["retarget"] + state["ok"])
    check("a blocked clip is not counted", "blocked" not in state["retarget"] + state["ok"])
    check("non-mural content is not counted", "short" not in state["retarget"] + state["ok"])
    check("an entry with no video id is not counted", "noid" not in state["retarget"] + state["ok"])

    # 2. Retargeting is idempotent and asks for the insert again.
    man2 = {"videos": [entry("a"), entry("b", added=True)]}
    changed = ap.retarget(man2, "PLMURAL")
    check("retarget reports the entries it moved", changed == ["a", "b"])
    check("retarget clears playlist_added so the insert runs",
          all(not e["playlist_added"] for e in man2["videos"]))
    check("retarget is a no-op the second time", ap.retarget(man2, "PLMURAL") == [])

    # 3. "Done" needs both the playlist and the insert flag.
    done = ap.plan({"videos": [entry("a", playlist="PLMURAL", added=True)]}, ledger)
    check("an inserted episode is done", done["ok"] == ["a"] and not done["missing"])
    pend = ap.plan({"videos": [entry("a", playlist="PLMURAL", added=False)]}, ledger)
    check("an episode pointed at the list but never inserted is missing",
          pend["missing"] == ["a"] and not pend["ok"])

    # 4. No recorded playlist id = nothing can be called done (BLOCKED, never a pass).
    empty = ap.plan({"videos": [entry("a", playlist="PLMURAL", added=True)]}, {"channels": {}})
    check("without a recorded id every episode is still work", empty["retarget"] == ["a"])
    check("series_id reads only the recorded id", ap.series_id(ledger) == "PLMURAL"
          and ap.series_id({}) == "")

    # 5. The ledger records the id once and keeps it.
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "playlists.json")
        ap.save_json(path, {"channels": {}})
        doc = ap.load_json(path, {"channels": {}})
        ap.record_series(doc, "PLNEW", when="2026-12-22T00:00:00+00:00")
        ap.save_json(path, doc)
        back = ap.load_json(path, {"channels": {}})
        check("the id round-trips through the ledger", ap.series_id(back) == "PLNEW")
        check("the ledger names the playlist it points at",
              back["channels"][ap.SERIES_KEY][ap.SERIES]["title"] == ap.PLAYLIST_TITLE)

    # 5b. The live-description line: inserted once, above the follow prompt.
    desc = "หัวข้อ\n\nเนื้อเรื่อง\n\nฝากกดติดตามช่อง PCSEV เพื่อรับเรื่องเล่า\n\n— เครดิต —"
    out = ap.with_funnel(desc, "PLMURAL")
    check("the funnel line lands above the follow prompt",
          out.index("playlist?list=PLMURAL") < out.index(ap.FOLLOW_LINE))
    check("the funnel line is added exactly once", out.count("playlist?list=PLMURAL") == 1)
    check("linking twice changes nothing", ap.with_funnel(out, "PLMURAL") == out)
    check("with no follow prompt the line is appended",
          ap.with_funnel("ก\n\nข", "PLMURAL").rstrip().endswith("playlist?list=PLMURAL"))
    check("with no playlist id the description is untouched",
          ap.with_funnel(desc, "") == desc)

    # 6. The real repo must satisfy the invariant.
    real_manifest = ap.load_json(ap.MANIFEST, {"videos": []})
    real_ledger = ap.load_json(ap.LEDGER, {"channels": {}})
    pid = ap.series_id(real_ledger)
    live = [e for e in real_manifest.get("videos", []) if ap.is_mural(e)]
    if not pid:
        # BLOCKED, not a pass: with no recorded id the funnel cannot be checked at
        # all, and a check that cannot run must go red (AGENTS.md).
        print(f"  FAIL the series playlist is not recorded in "
              f"{os.path.relpath(ap.LEDGER, ROOT)}")
        print("       BLOCKED: run the pcsev-playlist workflow to create it")
        print(f"\n{1} check(s) FAILED")
        return 2
    check(f"the series playlist is recorded in {os.path.relpath(ap.LEDGER, ROOT)}", True)
    wrong = [(e.get("key"), e.get("playlist")) for e in live if e.get("playlist") != pid]
    check(f"all {len(live)} live mural episode(s) point at the series playlist", not wrong)
    if wrong:
        print(f"       still on another playlist: {wrong[:4]}")

    print(f"\n{'all checks passed' if not fails else f'{fails} check(s) FAILED'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
