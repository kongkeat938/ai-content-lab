#!/usr/bin/env python3
"""Cut the next Short out of a long-form that already passed the gate.

One chapter of the episode, 45 s or so, in the same 2160x3840 frame af_short_cut.py uses, plus
the title and description the upload rail needs. The index is the number of Shorts already cut
for that key, so each build emits the next chapter and no chapter is cut twice.

Exit 0 = cut, 3 = every chapter already has a Short (a wait, not a fault), 2 = usage/IO.

    python3 scripts/cut_short_from_episode.py --video work/pcsev/video.mp4 \
        --receipt work/pcsev/receipt.json --key ramakien_14 --spec content/af_longform/ramakien_14/spec.json
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHANNEL_URL = "https://www.youtube.com/channel/UC7gCIu4G_7QCEJ8hJ-34zoQ"
TITLE_MAX = 90


def normalize(path: str) -> None:
    """Bring the cut to -14 LUFS / -1.5 dBTP with the picture copied.

    A cut inherits whatever level the episode was mastered at, and the gate holds anything more
    than 8 LU from -14 (YouTube only turns a loud file down; a quiet one just plays quiet).
    """
    import af_short_build

    tmp = path + ".norm.mp4"
    subprocess.run([af_short_build.ffmpeg(), "-y", "-v", "error", "-i", path,
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", tmp],
                   check=True, stdin=subprocess.DEVNULL)
    os.replace(tmp, path)


def next_index(pack_dir: str, key: str, chapters: int) -> int:
    return len(glob.glob(os.path.join(pack_dir, key, "*.mp4")))


def title_for(section: dict, key: str, index: int) -> str:
    caption = (section.get("caption") or "").strip()
    title = caption or f"{key} ตอนที่ {index + 1}"
    return title[:TITLE_MAX]


LEDGERS = ("content/ch4_publish.json", "content/ch1_publish.json", "content/ch2_publish.json")


def resolve_video_id(key: str) -> str:
    """The published id of the episode this key names, or "" when it is not published yet.

    A Short that points at the channel page is the defect (K 2026-12-29): the viewer taps, lands on
    a shelf, and leaves. So the id is looked up in the publish ledgers instead of being passed in by
    hand, and a Short with no episode to point at is not written at all.
    """
    root = os.path.dirname(HERE)
    for rel in LEDGERS:
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            continue
        try:
            vids = json.load(open(path, encoding="utf-8")).get("videos") or []
        except (OSError, ValueError):
            continue
        for v in vids:
            content = str(v.get("content") or "").rstrip("/")
            if content.endswith(key) and v.get("video_id") and v.get("state", "published") == "published":
                return str(v["video_id"])
    return ""


def description_for(section: dict, episode_url: str) -> str:
    text = (section.get("text") or "").strip()
    first = text.split(". ")[0].strip()
    head = first if first else "คลิปสั้นจากจิตรกรรมไทย"
    return f"{head}\n\nดูคลิปเต็มได้ที่นี่: {episode_url}\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--receipt", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--pack-dir", default="content/af_shorts")
    ap.add_argument("--spec", default="", help="the spec the episode was built from")
    ap.add_argument("--section", type=int, help="force a chapter instead of the next uncut one")
    ap.add_argument("--video-id", default="",
                    help="the live long-form's id, when it is already published, so the "
                         "description links the episode instead of the channel")
    a = ap.parse_args(argv)

    for path in (a.video, a.receipt):
        if not os.path.exists(path):
            print(f"2: no {path}", file=sys.stderr)
            return 2
    receipt = json.load(open(a.receipt, encoding="utf-8"))
    if receipt.get("verdict") not in (None, "pass"):
        # A Short must not promote an episode its own gate refused.
        print(f"not cutting: the render's verdict is {receipt.get('verdict')!r}")
        return 0
    chapters = receipt["video_info"]["chapter_seconds"]
    sections = []
    if a.spec and os.path.exists(a.spec):
        sections = json.load(open(a.spec, encoding="utf-8")).get("sections") or []

    index = a.section if a.section is not None else next_index(a.pack_dir, a.key, len(chapters))
    if index >= len(chapters):
        print(f"nothing waiting: {index} Shorts already cut from {len(chapters)} chapters of {a.key}")
        return 3

    out_dir = os.path.join(a.pack_dir, a.key)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{a.key}_s{index}.mp4")
    subprocess.run([sys.executable, os.path.join(HERE, "af_short_cut.py"),
                    "--video", a.video, "--receipt", a.receipt,
                    "--section", str(index), "--out", out], check=True,
                   stdin=subprocess.DEVNULL)

    normalize(out)

    section = sections[index] if index < len(sections) else {}
    base = os.path.splitext(out)[0]
    open(base + ".title.txt", "w", encoding="utf-8").write(title_for(section, a.key, index) + "\n")
    vid = a.video_id or resolve_video_id(a.key)
    if not vid:
        # No channel-page fallback: a Short that cannot name its episode is not published.
        print(f"BLOCKED: {a.key} has no published video_id in the ledgers -- the Short would point "
              f"at the channel page instead of the episode. Publish the episode, then re-run.",
              file=sys.stderr)
        return 3
    link = f"https://youtu.be/{vid}"
    open(base + ".desc.txt", "w", encoding="utf-8").write(description_for(section, link))
    json.dump({"long_video_id": vid,
               "long_duration_sec": float(receipt.get("video_info", {}).get("duration_sec") or 0),
               "chapter_index": index, "key": a.key},
              open(base + ".meta.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"cut {out} from chapter {index}, links {link}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
