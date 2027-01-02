#!/usr/bin/env python3
"""The first two minutes get their own gate (gm plan, 2027-01-02).

Measured: every dharma long-form loses 61-83 points of retention between minute 1 and minute 2 and then
flattens (minute 5 = 13-24%). A 90-minute file whose second minute is empty cannot be saved later, so the
opening is judged on its own, twice:

  text  -- the subject the title promises must be spoken inside the first 120 s, and the opening must not
           be filler (a greeting that says nothing). This is the "what you hear is not what the cover
           promised" cliff.
  voice -- the first 120 s must not be emptier than the file's own body: the measured speech ratio of the
           opening may not fall more than OPENING_DROP behind the whole track, and no hole inside it may
           exceed OPENING_GAP_MAX.

Both rules are relative to the file that carries them, so a slow, calm narration is not refused for being
slow -- only an opening that is emptier than the rest of the same file.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OPENING_SEC = 120.0
OPENING_GAP_MAX = 1.2      # tighter than the 2.0 s whole-file rule: the opening is where a hole reads as the end
OPENING_DROP = 0.10        # the opening may be 10 points emptier than the body, not more
ABS_FLOOR = 0.78
CHARS_PER_SEC = 14.1

import audio_flow_guard  # noqa: E402  (same directory; shares the ffmpeg/ffprobe lookup)
GREETINGS = ("สวัสดี", "ยินดีต้อนรับ", "ขอต้อนรับ", "วันนี้เรามา", "ก่อนที่เราจะเริ่ม")


def spoken(text: str) -> str:
    return re.sub(r"\[[^\]]*\]|\s+", "", text or "")


GLUE = ("ก่อนนอน", "หลับถึงเช้า", "ถึงเช้า", "หลับ", "นาที", "ชั่วโมง", "รวมชุด", "รวม", "ตอน",
        "ชุด", "เต็ม", "ตอนเดียว", "ปล่อยใจ", "ผ่อนคลาย")


def subject_words(title: str) -> list:
    """The subject a Thai title promises, with the packaging words taken out.

    Thai has no spaces, so the title is cut on the words that only describe the format ("ก่อนนอน",
    "90 นาที", "รวมชุด") and what is left is the promise the viewer clicked for.
    """
    t = re.sub(r"\d+", " ", title or "")
    for g in GLUE:
        t = t.replace(g, " ")
    runs = [r for r in re.split(r"[^ก-๙]+", t) if len(r) >= 3]
    return runs or [w for w in re.split(r"[^ก-๙]+", title or "") if w]


def text_problems(title: str, script: str) -> list:
    """What the opening text promises is what the viewer came for."""
    why = []
    head = spoken(script)[:int(OPENING_SEC * CHARS_PER_SEC)]
    if not head:
        return ["the script is empty; nothing is promised in the first 120 s"]
    words = subject_words(title)
    if words and not any(w in head for w in words):
        why.append(f"the first 120 s never says {words[0]!r}, which the title promises "
                   f"(subject words: {', '.join(words[:4])})")
    lead = head[:120]
    for g in GREETINGS:
        if lead.startswith(g):
            why.append(f"the opening is a greeting ({g!r}); say what the listener gets tonight instead")
            break
    return why


def ffmpeg_bin() -> str:
    from shutil import which
    found = which("ffmpeg")
    if found:
        return found
    import static_ffmpeg
    static_ffmpeg.add_paths()
    return which("ffmpeg")


def measure_window(path: str, end: float = OPENING_SEC) -> dict:
    """Speech ratio and longest hole inside [0, end] of the voice track."""
    tmp = path + ".first2min.wav"
    ff = ffmpeg_bin()
    try:
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", path, "-t", str(end),
                        "-ac", "1", "-ar", "16000", tmp], check=True, capture_output=True)
        proc = subprocess.run([ff, "-hide_banner", "-nostats", "-i", tmp, "-af",
                               "silencedetect=noise=-45dB:d=0.30", "-f", "null", "-"],
                              capture_output=True, text=True)
        dur = float(subprocess.run([audio_flow_guard.probe_bin(), "-v", "error", "-show_entries",
                                    "format=duration", "-of", "csv=p=0", tmp],
                                   capture_output=True, text=True).stdout.strip() or 0)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    gaps, start = [], None
    for line in proc.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            start = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            gaps.append((start, float(m.group(1))))
            start = None
    if start is not None and dur:
        gaps.append((start, dur))
    silence = sum(b - a for a, b in gaps)
    return {"seconds": round(dur, 2), "speech_ratio": round((dur - silence) / dur, 3) if dur else 0.0,
            "max_gap": round(max((b - a for a, b in gaps), default=0.0), 2),
            "gaps": [(round(a, 2), round(b, 2)) for a, b in gaps]}


def audio_problems(voice: str) -> list:
    why = []
    opening = measure_window(voice, OPENING_SEC)
    whole = measure_window(voice, 10 ** 6)
    if opening["seconds"] < 10:
        return [f"only {opening['seconds']}s of audio: the opening cannot be judged"]
    if opening["speech_ratio"] < ABS_FLOOR:
        why.append(f"the first 120 s is {opening['speech_ratio'] * 100:.0f}% speech "
                   f"(floor {ABS_FLOOR * 100:.0f}%)")
    if opening["speech_ratio"] < whole["speech_ratio"] - OPENING_DROP:
        why.append(f"the opening is {100 * (whole['speech_ratio'] - opening['speech_ratio']):.0f} points "
                   f"emptier than the rest of the same file (whole {whole['speech_ratio'] * 100:.0f}%, "
                   f"opening {opening['speech_ratio'] * 100:.0f}%, allowed drop "
                   f"{OPENING_DROP * 100:.0f})")
    if opening["max_gap"] > OPENING_GAP_MAX:
        worst = max(opening["gaps"], key=lambda g: g[1] - g[0])
        why.append(f"{worst[1] - worst[0]:.1f}s of silence at {worst[0]:.0f}s inside the first 120 s "
                   f"(max {OPENING_GAP_MAX}s)")
    return why


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="")
    ap.add_argument("--script", help="a .txt file or a directory of numbered pieces")
    ap.add_argument("--voice", default="", help="the narration track, before the music bed")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    text, why = "", []
    if a.script:
        if os.path.isdir(a.script):
            text = "".join(open(os.path.join(a.script, f), encoding="utf-8").read()
                           for f in sorted(os.listdir(a.script))
                           if f.endswith(".txt") and f[0].isdigit())
        elif os.path.exists(a.script):
            text = open(a.script, encoding="utf-8").read()
        else:
            print(f"BLIND: no script at {a.script}", file=sys.stderr)
            return 2
    if not text and not a.voice:
        print("BLIND: nothing to judge (pass --script and/or --voice)", file=sys.stderr)
        return 2
    if a.title:
        why += text_problems(a.title, text)
    if a.voice:
        if not os.path.exists(a.voice):
            print(f"BLIND: no voice track at {a.voice}", file=sys.stderr)
            return 2
        why += audio_problems(a.voice)

    out = {"verdict": "refuse" if why else "pass", "problems": why,
           "opening_sec": OPENING_SEC, "subject": subject_words(a.title)}
    print(json.dumps(out, ensure_ascii=False) if a.json else
          ("REFUSE: " + "; ".join(why) if why else "PASS: the first 120 s keeps its promise"))
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main())
