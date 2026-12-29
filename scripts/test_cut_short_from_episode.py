#!/usr/bin/env python3
"""The funnel producer: one chapter of a finished episode becomes one Short, once.

Measured 2026-12-24: the Shorts pool was empty because nothing ever put a clip in it, and the
drawn-card builder that tried was refused by the gate three times. This drives the real cut on
a synthetic episode (ffmpeg testsrc + tone) so the wiring is proven before a 40-minute render
depends on it: chapter N is cut, the title comes from the spec caption, the description from
the narration, and the next call takes chapter N+1 rather than cutting N again.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import af_short_build as ffmpeg_owner  # ffmpeg()/ffprobe() with the sys.path guard
import upload_gate
import cut_short_from_episode as cse

fails = []


def check(ok: bool, what: str, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}{' -- ' + detail if detail else ''}")
    if not ok:
        fails.append(what)


print("one chapter of an episode becomes one Short")
ff = ffmpeg_owner.ffmpeg()
os.environ["PATH"] = os.path.dirname(ffmpeg_owner.ffprobe()) + os.pathsep + os.environ["PATH"]

with tempfile.TemporaryDirectory() as tmp:
    ep = os.path.join(tmp, "episode.mp4")
    # The picture has to travel: a still episode is refused by af_short_cut now
    # (measured 2026-12-27, a real Short was refused as "ภาพนิ่งค้างตลอดทั้งคลิป").
    subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", "30", "-vf", "crop=640:360:'(in_w-out_w)*t/30':0",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    "-ac", "2", "-shortest", ep], check=True, stdin=subprocess.DEVNULL)
    receipt = os.path.join(tmp, "receipt.json")
    json.dump({"video_info": {"chapter_seconds": [6.0, 6.0, 6.0]}},
              open(receipt, "w", encoding="utf-8"))
    spec = os.path.join(tmp, "spec.json")
    json.dump({"sections": [
        {"caption": "หินที่หายไปทุกคืน", "text": "ทางถมทะเลทำเสร็จแล้ว. แต่ยังข้ามไม่ได้."},
        {"caption": "ใครขโมยหิน", "text": "คนดูเดินผ่านตอนนี้บ่อยที่สุด."},
    ]}, open(spec, "w", encoding="utf-8"))
    pack = os.path.join(tmp, "af_shorts")

    # A Short must name its episode (K 2026-12-29). The demo key is not in any publish ledger, so
    # the id is passed the way a published episode's id would be found.
    EP_ID = "DEMO1234567"
    rc = cse.main(["--video", ep, "--receipt", receipt, "--key", "demo_ep",
                   "--pack-dir", pack, "--spec", spec, "--video-id", EP_ID])
    check(rc == 0, "the first call cuts a chapter")
    s0 = os.path.join(pack, "demo_ep", "demo_ep_s0.mp4")
    check(os.path.exists(s0), "chapter 0 lands in the pool as demo_ep_s0.mp4")
    check(os.path.exists(s0.replace(".mp4", ".title.txt")), "a title file is written")
    title = open(s0.replace(".mp4", ".title.txt"), encoding="utf-8").read().strip()
    check(title == "หินที่หายไปทุกคืน", "the title is the spec caption", title)
    desc = open(s0.replace(".mp4", ".desc.txt"), encoding="utf-8").read()
    check(desc.startswith("ทางถมทะเลทำเสร็จแล้ว"), "the description opens with the narration")
    check(f"https://youtu.be/{EP_ID}" in desc, "the description links the episode itself", desc[:120])
    check("youtube.com/channel/" not in desc and "youtube.com/@" not in desc,
          "the description does not fall back to a channel page", desc[:120])
    meta = json.load(open(s0.replace(".mp4", ".meta.json"), encoding="utf-8"))
    check(meta.get("long_video_id") == EP_ID, "the pack records which episode it came from",
          str(meta))

    rc = cse.main(["--video", ep, "--receipt", receipt, "--key", "demo_ep",
                   "--pack-dir", pack, "--spec", spec, "--video-id", EP_ID])
    check(rc == 0 and os.path.exists(os.path.join(pack, "demo_ep", "demo_ep_s1.mp4")),
          "the second call cuts chapter 1, not chapter 0 again")
    t1 = open(os.path.join(pack, "demo_ep", "demo_ep_s1.title.txt"), encoding="utf-8").read().strip()
    check(t1 == "ใครขโมยหิน", "chapter 1 keeps its own title", t1)

    rc = cse.main(["--video", ep, "--receipt", receipt, "--key", "demo_ep",
                   "--pack-dir", pack, "--spec", spec, "--video-id", EP_ID])
    check(rc == 0, "the third call cuts the last chapter")
    rc = cse.main(["--video", ep, "--receipt", receipt, "--key", "demo_ep",
                   "--pack-dir", pack, "--spec", spec, "--video-id", EP_ID])
    check(rc == 3, "past the last chapter it says nothing is waiting (exit 3)")

    # An unpublished episode has no id to link, and a Short that points at the channel page is the
    # defect. The cut must refuse instead of writing a channel-page description.
    rc = cse.main(["--video", ep, "--receipt", receipt, "--key", "unpublished_ep",
                   "--pack-dir", pack, "--spec", spec])
    check(rc == 3 and not os.path.exists(os.path.join(pack, "unpublished_ep", "unpublished_ep_s0.desc.txt")),
          "no published id means no Short (exit 3, no channel-page link)")

    refused = os.path.join(tmp, "refused.json")
    json.dump({"verdict": "held", "video_info": {"chapter_seconds": [6.0]}},
              open(refused, "w", encoding="utf-8"))
    rc = cse.main(["--video", ep, "--receipt", refused, "--key", "refused_ep",
                   "--pack-dir", pack, "--spec", spec])
    check(rc == 0 and not os.path.exists(os.path.join(pack, "refused_ep")),
          "an episode whose gate said held yields no Short")

    # The source here is testsrc + a tone, so its own loudness and blockiness are not the
    # episode's; what the cut must get right is the frame, the channels and the length.
    import af_short_cut
    info = af_short_cut.probe(s0)
    vs = next(x for x in info["streams"] if x["codec_type"] == "video")
    aus = next(x for x in info["streams"] if x["codec_type"] == "audio")
    check((vs["width"], vs["height"]) == (2160, 3840), "the cut is 2160x3840",
          f"{vs['width']}x{vs['height']}")
    check(int(aus["channels"]) >= 2 and int(aus["sample_rate"]) >= 44100,
          "the cut keeps the episode's stereo 44.1 kHz+ audio",
          f"{aus['channels']}ch {aus['sample_rate']}Hz")
    dur = float(info["format"]["duration"])
    check(5.0 <= dur <= 9.0, "the cut is one chapter (6 s here), not the whole episode", f"{dur:.1f}s")

    # A cut inherits its episode's level and band; both are the gate's business, so the producer
    # must hand it something it can pass. The picture here is testsrc noise, so blockiness is
    # excluded -- that is the fixture's fault, not the cut's.
    probs, _ = upload_gate.measured_problems(s0, with_video=True)
    fatal = [p for p in probs if "blockiness" not in p]
    check(fatal == [], "the cut clears the gate's audio rules (level, band, silence)", str(fatal))

print()
if fails:
    print(f"FAILED ({len(fails)})")
    sys.exit(1)
print("PASS: chapter N is cut once, titled from the spec, at 4K with the episode audio")
