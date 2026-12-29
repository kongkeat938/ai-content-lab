#!/usr/bin/env python3
"""Every rule in K's list must be able to refuse, and the clean case must pass.

Measured 2026-12-29: the pool's 343 GenX Shorts open with the permission shape K banned, the
dharma long-form prompt asked for a body-scan in the first line, and the dharma description
carried a link to PCSEV. Each of those is a case here; the guard has to fail on it.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import af_metadata_and_hook_guard as G  # noqa: E402
import hook_shapes as H  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    if not ok:
        FAILS.append(what)
    print(f"{'ok  ' if ok else 'FAIL'} {what}")


def rules(problems) -> set:
    return {r for r, _d in problems}


CLEAN_HOOK = "ตอนที่ปิดประตูรถแล้วยังนั่งอยู่ในนั้นต่อ"
CLEAN_TITLE = "คืนนี้ใจยังหนักอยู่"


def main() -> int:
    # (1) the clean case must pass -- otherwise every other case proves nothing
    clean = G.audit(CLEAN_TITLE, "ฟังต่อทุกคืน", None, "genx", script="เรื่องเล่าคืนนี้",
                    hook=CLEAN_HOOK, episode_index=0)
    check(clean == [], f"a clean genx episode passes ({clean})")

    # (2) title over 75 characters
    long_title = "ก" * 76
    check("title_length" in rules(G.audit(long_title, "", None, "genx")),
          "a 76-character title is refused")

    # (3) a title cut mid-word, only visible against its source
    src = "คืนนี้ลองวางมือถือแล้วคว่ำฝ่ามือลงบนเตียง"
    cut = src[:20]
    check("truncated_thai" in rules(G.audit(cut, "", None, "dharma", source=src)),
          "a title sliced mid-word is refused")

    # (4) K's banned openers
    for bad in ("คุณมีสิทธิ์พักโดยไม่ต้องขอโทษใคร", "คุณไม่ต้องรีบตอบไลน์ใคร",
                "คุณอนุญาตให้ตัวเองพักได้"):
        check("banned_opener" in rules(G.audit(CLEAN_TITLE, "", None, "genx", hook=bad,
                                              episode_index=1)),
              f"hook '{bad[:14]}...' is refused as a banned opener")

    # (5) a physical instruction inside the first 60 s, and the same words at the end
    head = "วางมือบนหน้าท้องแล้วค่อย ๆ หายใจ" + " เรื่องเล่าคืนนี้" * 80
    check("physical_opener" in rules(G.audit(CLEAN_TITLE, "", None, "dharma", script=head)),
          "a physical instruction in the first 60 s is refused (dharma)")
    tail = "เรื่องเล่าคืนนี้" * 90 + " สุดท้ายลองวางมือบนหน้าท้องแล้วปล่อยใจ"
    check("physical_opener" not in rules(G.audit(CLEAN_TITLE, "", None, "dharma", script=tail)),
          "the same relaxation words at the END are allowed")

    # (6) English slug leakage
    check("english_slug" in rules(G.audit(CLEAN_TITLE, "open · body · breath", None, "dharma")),
          "an English slug list in the description is refused")

    # (7) a link to the sibling channel
    dharma_with_genx = f"ดูต่อที่ https://www.youtube.com/channel/{G.CHANNELS['genx']['id']}"
    check("cross_channel_link" in rules(G.audit(CLEAN_TITLE, dharma_with_genx, None, "dharma")),
          "a genx link inside a dharma description is refused")
    genx_with_dharma = "ติดตาม @Farmmer-n9t ด้วย"
    check("cross_channel_link" in rules(G.audit(CLEAN_TITLE, genx_with_dharma, None, "genx")),
          "a dharma handle inside a genx description is refused")

    # (8) minutes that disagree with the real file
    check("minute_mismatch" in rules(G.audit("ธรรมะก่อนนอน 90 นาที", "", 99 * 60, "dharma")),
          "a title saying 90 min for a 99-minute file is refused")
    check("minute_mismatch" not in rules(G.audit("ธรรมะก่อนนอน 99 นาที", "", 99 * 60, "dharma")),
          "the same title with the real minute count passes")

    # (9) the hook shape must match the episode index
    shape0 = H.shape_for(0)
    check("hook_shape" in rules(G.audit(CLEAN_TITLE, "", None, "genx", hook="ความจริงคือทุกคนเหนื่อย",
                                       episode_index=0)),
          f"episode 0 needs '{shape0['name']}' and refuses another shape")
    check("hook_shape" not in rules(G.audit(CLEAN_TITLE, "", None, "genx",
                                           hook="ความจริงคือทุกคนเหนื่อย", episode_index=1)),
          "episode 1 accepts the counter-current truth shape")

    # (10) selling a service
    check("sales_link" in rules(G.audit(CLEAN_TITLE, "สนใจจ้างทำคลิป ทักได้เลย", None, "dharma")),
          "a service-selling line is refused")

    # (11) the CLI exits 1 on a refusal and 0 on a clean spec
    tmp = tempfile.mkdtemp()
    good = os.path.join(tmp, "good.json")
    bad = os.path.join(tmp, "bad.json")
    json.dump({"title": CLEAN_TITLE, "hook": CLEAN_HOOK, "lines": ["หนึ่ง", "สอง", "สาม"]},
              open(good, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"title": CLEAN_TITLE, "hook": "คุณไม่ต้องรีบตอบไลน์ใคร",
               "lines": ["หนึ่ง", "สอง", "สาม"]}, open(bad, "w", encoding="utf-8"),
              ensure_ascii=False)
    rc_good = G.main(["--channel", "genx", "--spec", good, "--episode-index", "0", "--stage", "tts"])
    rc_bad = G.main(["--channel", "genx", "--spec", bad, "--episode-index", "0", "--stage", "tts"])
    check(rc_good == 0, "the CLI exits 0 on a clean spec")
    check(rc_bad == 1, "the CLI exits 1 on a banned opener")

    # (12) a real file's duration is what counts, and a missing file is BLIND (exit 2)
    media = os.path.join(tmp, "silence.mp3")
    ffmpeg = G.find_binary("ffmpeg")
    if not os.path.isabs(ffmpeg):
        ffmpeg = ""
    made = subprocess.run([ffmpeg or "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                           "anullsrc=r=24000:cl=mono", "-t", "3", media],
                          capture_output=True) if ffmpeg else None
    if made is None:
        class _Skip:
            returncode = 1
        made = _Skip()
    if made.returncode == 0:
        rc = G.main(["--channel", "dharma", "--title", "ทดสอบ 1 นาที", "--media", media])
        check(rc == 1, "a 3-second file behind a '1 นาที' title is refused")
    else:
        print("skip ffmpeg fixture (no encoder in this box)")
    try:
        rc_blind = G.main(["--channel", "dharma", "--title", "ทดสอบ", "--media",
                           os.path.join(tmp, "missing.mp4")])
    except SystemExit as exc:          # BLIND raises instead of returning
        rc_blind = exc.code
    check(rc_blind == 2, "an unreadable file is BLIND (exit 2), not a pass")

    print(f"\n{'FAILED (' + str(len(FAILS)) + ')' if FAILS else 'PASS: 20 checks'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
