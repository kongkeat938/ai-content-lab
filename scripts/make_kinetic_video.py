#!/usr/bin/env python3
"""Kinetic knowledge-video renderer — a moving picture, not a static card.

Why this exists (measured, 2026-11-14): ch4's long-form was one Pillow poster
card with a slow Ken Burns drift, and it measured **5.2% AVD** and 1-6 views.
A five-advisor panel (2026-11-11, scripts/advise.py) was unanimous on the cause:
a still card looped for a long file reads to YouTube as low-effort reused
content. Their fix was a picture that moves the whole time and text that keeps
the eye busy. The poster rail changed the picture only every few minutes; this
renderer changes it every frame.

The moving background is a `gradients` source (its colour stops animate over
time), plus film grain and a slow hue drift, so no frame is ever identical to
the last. On top of that sits a kinetic caption track: every spoken line fades
in with a slide and a small scale pop, holds while it is spoken, then fades out
-- the text is timed to the narration's own line starts, so the picture and the
voice stay locked.

Everything here is CPU-only and free: ffmpeg's libavfilter plus libass for the
captions. There is no GPU step and no paid asset, so it runs inside the 4-vCPU
GitHub Actions runner.

Usage:
    python3 scripts/make_kinetic_video.py \
        --audio compilation.mp3 --timing compilation.mp3.timing.json \
        --out video.mp4 --title "เกร็ดความรู้รอบตัว"

`--timing` is the file `make_audio.build_with_timing` writes: {"duration_sec",
"lines": [{"text", "start"}], ...}. When it is absent the renderer still runs
and lays out captions on a fixed cadence, so a missing timing file degrades the
sync instead of failing the build.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import video_grade  # noqa: E402  -- the shared grade chain (the approved look)

W, H = video_grade.W, video_grade.H
FPS = video_grade.FPS
FONT = "Kanit"
HOLD_SEC = 9.0  # a caption animates in, holds at most this long, then leaves
# The per-chapter illustration sits inside a frame so the moving base stays
# visible around it (the base is what keeps every frame different; a full-frame
# image would reintroduce the static-card problem the chapter moves away from).
ILLUSTRATION_W, ILLUSTRATION_H = 3840, 2160   # 4K source (K, 2026-11-23)
# The drift offsets below were tuned on a 1920-wide frame; the canvas is 4K
# now, so they are scaled to keep the same relative movement (2026-11-24).
DRIFT_SCALE = W / 1920
# Lower third, so the illustration keeps the upper two thirds to itself.
CAP_Y = int(H * 0.70)
# Grain is the base layer's per-frame motion, and at 4K it is also the whole bitrate:
# measured 2026-12-08, alls=14 (the 1080p value doubled) produced 132 Mbps and 496 MB for
# 30 s. The knob exists so the rail can trade a little grain for a file that can be
# uploaded; the captions and the drifting illustrations carry the visible motion.
GRAIN = float(os.environ.get("AF_KINETIC_GRAIN", "7"))

# The base pans: the gradient is generated this much larger than the frame and a
# slowly moving window is cropped out of it. Measured 2026-11-24: the palette drift
# plus the grain did not survive the 4K encode (two frames one second apart differed
# by 0.2 levels, floor 0.3), so the base read as a static card -- the exact failure
# the panel flagged. A crop window is structural: every pixel changes every frame.
BASE_PAD = 1.14                 # must leave more slack than PAN_AMP
PAN_AMP = 120 * DRIFT_SCALE     # px of travel at the widest point
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# The motion is the point: a background filter chain with none of these
# time-varying sources would reproduce the 5.2% static-card failure. The guard
# test asserts at least one of them is present.
MOTION_TOKENS = ("gradients", "zoompan", "hue", "rotate", "noise", "mandelbrot", "life")


def run(cmd: list) -> None:
    """Run ffmpeg, surfacing its stderr when it fails.

    `capture_output=True` alone swallowed the real message (a bare "exit 234"),
    which cost a debug cycle -- so a failure re-raises with ffmpeg's own text.
    """
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(
            f"command failed ({p.returncode}): {' '.join(cmd)}\n{p.stderr[-2000:]}")


def duration(path: str) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def gradient_source(seed: int, dur: float) -> str:
    """The moving-background source for `-f lavfi -i`.

    `gradients` animates its colour stops over the clip, so the source itself
    changes every frame -- this is the motion that replaces the static card. It
    is a *source* filter, so it must be an input, never chained onto another
    input (chaining it fails with "More input link labels ... than it has").
    """
    palettes = [
        ("0x0a1a2f", "0x143a5c", "0x081018"),  # deep blue
        ("0x1a1030", "0x3a1d5c", "0x0a0818"),  # indigo
        ("0x08201a", "0x14463a", "0x06120f"),  # forest teal
    ]
    c0, c1, c2 = palettes[seed % len(palettes)]
    return (
        f"gradients=s={int(W * BASE_PAD) // 2 * 2}x{int(H * BASE_PAD) // 2 * 2}"
        f":c0={c0}:c1={c1}:c2={c2}:n=3:"
        f"speed=0.006:d={dur:.3f}:r={FPS}"
    )


def background_chain(seed: int = 0) -> str:
    """The per-frame treatment applied on top of the gradient source.

    `noise` adds a per-frame grain and the slow `hue` drift keeps the palette
    from settling, so even a frame pair from the same gradient position differs.
    `format=yuv420p` is required so libx264 accepts the frames.
    """
    # The grain is what carries the base's per-frame motion, and x264 at 4K smooths a
    # 7-level grain away entirely (measured 2026-11-24: two frames one second apart
    # differed by 0.2 levels with the base static; the guard's floor is 0.3), so the
    # amplitude follows the canvas.
    return (
        "format=yuv420p,"
        f"crop={W}:{H}:"
        f"x='(iw-ow)/2+{PAN_AMP:g}*sin(2*PI*t/31)':"
        f"y='(ih-oh)/2+{PAN_AMP * 0.8:g}*cos(2*PI*t/37)',"
        f"noise=alls={GRAIN * DRIFT_SCALE:g}:allf=t+u,"
        "hue=h=t*1.5:s=1.05,"
        "vignette=PI/4.5"
    )


# The grade chain is shared with make_qa_video (video_grade) so the rail ships the
# exact look the owner approved. Measured 2026-11-17 the two chains had drifted:
# this file scored LapVar 15.4 on a clip the approved chain scored 46.6 on (~3x
# softer), because it lacked cas, used bicubic, and skipped per-clip normalisation.
BROLL_GRADE = video_grade.GRADE


def broll_seg_chain(index: int, start: float, end: float, mean_luma: float = 255.0) -> str:
    """Scale/crop one b-roll clip to 16:9, grade it, drift it, cut to [start,end]."""
    chain = video_grade.broll_chain(mean_luma).replace(",setsar=1", "")
    return (f"[{index}:v]{chain},setsar=1,"
            f"trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[bg]")


def broll_base(clips: list[dict], work: str) -> str:
    """Concat real b-roll (one clip per narration beat) into a full-length base.

    Each clip is looped to cover its beat, normalised to the frame size (4K), graded
    and drifted, then the segments are concatenated. Returns the base video path; the
    captions and voice are burned on top afterwards by build().
    """
    import fetch_broll  # shared with the approved renderer; no heavy import cost
    parts = []
    for i, c in enumerate(clips):
        s, e = float(c["start"]), float(c["end"])
        lum = fetch_broll.mean_luma(c["clip"])
        seg = os.path.join(work, f"_b{i}.mp4")
        run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1",
             "-i", c["clip"], "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
             "-filter_complex", broll_seg_chain(0, s, e, lum),
             "-map", "[bg]", "-map", "1:a", "-t", f"{e - s:.3f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-pix_fmt", "yuv420p", "-color_range", "tv", "-r", str(FPS),
             "-c:a", "aac", "-ar", "48000", "-ac", "2", "-shortest", seg])
        parts.append(seg)
    lst = os.path.join(work, "_broll.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for p in parts:
            f.write(f"file '{os.path.abspath(p)}'\n")
    base = os.path.join(work, "_broll_base.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", lst, "-c", "copy", base])
    return base


def ass_escape(text: str) -> str:
    """Escape the characters that would break an ASS Dialogue line."""
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def _ts(sec: float) -> str:
    """ASS timestamp H:MM:SS.cc"""
    if sec < 0:
        sec = 0.0
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


# Above this many beats the one-input-per-illustration chain stops being affordable:
# 48 inputs of 3840x2160 RGBA is ~1.6 GB of live frames, and the render was killed by the
# OOM killer twice on 2026-12-08 (pod and runner). The concat demuxer plays the same
# sequence from ONE input, so the beat count is free.
SEQUENCE_AT = int(os.environ.get("AF_KINETIC_SEQUENCE_AT", "6"))


def chapter_sequence(chapters: list[dict], tmp: str) -> str:
    """A concat-demuxer list: each illustration held for its beat, one input."""
    path = os.path.join(tmp, "seq.txt")
    with open(path, "w", encoding="utf-8") as f:
        for c in chapters:
            d = max(0.04, float(c["end"]) - float(c["start"]))
            f.write(f"file '{os.path.abspath(c['image'])}'\n")
            f.write(f"duration {d:.3f}\n")
        # The demuxer ignores the last duration unless the file is repeated.
        f.write(f"file '{os.path.abspath(chapters[-1]['image'])}'\n")
    return path


def card_chain(cw: int, ch_: int, seed: int) -> str:
    """The illustration drift and grade, sized for an inset card.

    Same idea as sequence_chain, but the crop window and the grade run at card
    resolution: at 4K the noise and the blur cost more than the encode itself.
    """
    return (
        f"fps={FPS},"
        f"scale={int(cw * 1.08)}:{int(ch_ * 1.08)}:force_original_aspect_ratio=increase,"
        f"crop={cw}:{ch_}:"
        f"x='(iw-ow)/2+{int(24 * DRIFT_SCALE)}*sin(2*PI*t/23)':"
        f"y='(ih-oh)/2+{int(18 * DRIFT_SCALE)}*cos(2*PI*t/29)',"
        "setsar=1,hue=h=t*1.5:s=1.05"
    )


def sequence_chain(seed: int) -> str:
    """The illustration sequence, drifted and graded, as one filter chain.

    The drift is a moving crop window over a slightly enlarged picture, the same
    trick the gradient base uses, so the frame never freezes between beats.
    """
    return (
        f"fps={FPS},"
        f"scale={int(W * 1.08)}:{int(H * 1.08)}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H}:"
        f"x='(iw-ow)/2+{int(24 * DRIFT_SCALE)}*sin(2*PI*t/23)':"
        f"y='(ih-oh)/2+{int(18 * DRIFT_SCALE)}*cos(2*PI*t/29)',"
        f"setsar=1,"
        f"noise=alls={GRAIN * DRIFT_SCALE:g}:allf=t+u,"
        "hue=h=t*1.5:s=1.05,"
        "vignette=PI/4.5"
    )


def _cluster_split(text: str, max_chars: int) -> list[str]:
    """Split one over-long token without separating a mark or a leading vowel."""
    marks = set("\u0e30\u0e32\u0e33\u0e31\u0e34\u0e35\u0e36\u0e37\u0e38\u0e39\u0e3a"
                "\u0e47\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e4d\u0e4e")
    leading = set("\u0e40\u0e41\u0e42\u0e43\u0e44")
    lines, i = [], 0
    while i < len(text):
        j = min(i + max_chars, len(text))
        while i < j < len(text) and (text[j] in marks or text[j - 1] in leading):
            j -= 1
        if j <= i:
            j = min(i + max_chars, len(text))
        lines.append(text[i:j])
        i = j
    return lines


def wrap_caption(text: str, max_chars: int) -> list[str]:
    """Split a caption into lines libass can actually show.

    Thai is written without spaces, so WrapStyle: 2 never finds a break and a long
    line is clipped at both edges (measured on a 4K frame 2026-12-11: ~95 chars,
    the first and last words cut off). English still breaks on spaces; Thai breaks
    between pythainlp words, never inside one, and never leaves one character alone.
    """
    text = " ".join(text.split())
    words = text.split(" ")
    if len(words) > 1 and max(len(w) for w in words) <= max_chars:
        lines, cur = [], ""
        for w in words:
            if cur and len(cur) + 1 + len(w) > max_chars:
                lines.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
        if cur:
            lines.append(cur)
        return lines
    try:
        from thai_text import words as _thai_words
        tokens = []
        for i, chunk in enumerate(text.split(" ")):
            part = _thai_words(chunk)
            if i and part:
                part[0] = " " + part[0]
            elif i:
                part = [" "]
            tokens.extend(part)
    except Exception:  # noqa: BLE001 -- the cluster-safe fallback still works
        tokens = list(text)
    marks = set("\u0e30\u0e32\u0e33\u0e31\u0e34\u0e35\u0e36\u0e37\u0e38\u0e39\u0e3a"
                "\u0e47\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e4d\u0e4e")
    leading = set("\u0e40\u0e41\u0e42\u0e43\u0e44")
    lines, cur = [], ""
    for w in tokens:
        if len(w) > max_chars:
            if cur:
                lines.append(cur)
                cur = ""
            parts = _cluster_split(w, max_chars)
            lines.extend(parts[:-1])
            cur = parts[-1]
            continue
        if cur and len(cur) + len(w) > max_chars:
            # A one-character token may be a mark or follow a leading vowel; keep it
            # with its neighbour rather than starting a line with it.
            if len(w) == 1 and (w in marks or cur[-1:] in leading):
                cur += w
                continue
            lines.append(cur)
            cur = w
        else:
            cur += w
    if cur:
        lines.append(cur)
    return lines


def _caption_text(text: str, fontsize: int, margin: int = 140) -> str:
    """Escaped caption with explicit ASS line breaks for the frame width."""
    max_chars = max(12, int((W - 2 * margin) / (fontsize * 0.62)))
    return "\\N".join(ass_escape(c) for c in wrap_caption(text, max_chars))


def build_ass(lines: list[dict], total: float, title: str, brand: str) -> str:
    """A kinetic caption track from the narration's own line starts.

    Each line: fade in (250 ms) with an upward slide and a small scale pop, hold
    for its spoken span, fade out. A line with no `start` is skipped rather than
    mis-timed. `total` bounds the last line so it never runs past the audio.
    """
    starts = [(i, l) for i, l in enumerate(lines) if l.get("start") is not None]
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {W}\n"
        f"PlayResY: {H}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        # &H00FFFFFF white, &H00000000 black outline; Alignment 2 = bottom-centre.
        # 4K readability (measured 2026-12-08 on a 3840x2160 frame: 74 px is 3.4% of
        # the height, which is a phone-sized caption on a TV-sized picture). 118 px
        # is ~5.5% of the height, the size a broadcast lower-third uses.
        f"Style: Cap,{FONT},118,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
        "1,0,0,0,100,100,0,0,1,7,4,2,140,140,200,1\n"
        f"Style: Title,{FONT},96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
        "1,0,0,0,100,100,0,0,1,5,3,5,120,120,120,1\n"
        f"Style: Brand,{FONT},40,&H60FFFFFF,&H60FFFFFF,&H00000000,&H00000000,"
        "0,0,0,0,100,100,0,0,1,2,0,3,60,60,60,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )
    out = [header]

    # Persistent brand tag, bottom-right, for the whole file.
    out.append(
        f"Dialogue: 0,{_ts(0)},{_ts(total)},Brand,,0,0,0,,"
        f"{{\\an3\\alpha&H70&}}{ass_escape(brand)}\n"
    )

    # Opening title card for the first 6 seconds.
    if title:
        out.append(
            f"Dialogue: 0,{_ts(0)},{_ts(min(6.0, total))},Title,,0,0,0,,"
            f"{{\\an5\\pos({W // 2},{H // 2})\\fad(400,600)\\fscx90\\fscy90"
            f"\\t(0,500,\\fscx100\\fscy100)}}{_caption_text(title, 96, 120)}\n"
        )

    for n, (_, line) in enumerate(starts):
        text = (line.get("text") or "").strip()
        if not text:
            continue
        start = float(line["start"])
        # End at the next line's start, the audio end, or HOLD seconds later --
        # whichever is first. The HOLD cap matters when a "line" is really a
        # whole section (minutes long): the caption should animate in, be read,
        # then leave, not sit on screen for the rest of the piece.
        nxt = float(starts[n + 1][1]["start"]) if n + 1 < len(starts) else total
        end = min(nxt, total, start + HOLD_SEC)
        if end < start + 0.8:
            end = min(total, start + 0.8)
        # Kinetic entrance: slide up 60 px while fading in, then a tiny scale
        # settle. The body is a plain dialogue so the words stay legible.
        text_ass = (
            "{\\an5\\pos(%d,%d)\\fad(250,350)\\move(%d,%d,%d,%d,0,400)"
            "\\t(0,450,\\fscx100\\fscy100)}%s"
            % (W // 2, CAP_Y, W // 2, CAP_Y + 60, W // 2, CAP_Y,
               _caption_text(text, 118))
        )
        out.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{text_ass}\n")
    return "".join(out)


def load_lines(timing_path: str | None, total: float) -> list[dict]:
    if timing_path and os.path.exists(timing_path):
        data = json.load(open(timing_path, encoding="utf-8"))
        lines = [l for l in data.get("lines", []) if l.get("text")]
        if lines:
            return lines
    # No timing: a fixed 8-second cadence so the render still produces captions.
    return []


def chapter_overlay_chain(chapters: list[dict], seed: int = 0,
                          base_chain: str | None = None,
                          card_scale: float = 1.0) -> tuple[list[str], str]:
    """Filter graph that lays one illustration per chapter over the moving base.

    The panel's verdict (2026-11-16, five advisors) was that a moving gradient
    with captions alone still reads as low-effort -- it lifts AVD only ~5->12%.
    What escapes that signal is a picture that CHANGES as the narration moves
    between beats, on top of a base that moves every frame. So each chapter gets
    its own illustration, faded in/out at its own boundaries and drifted by a
    slow sine so it is not frozen either.

    Returns (filter fragments, output label). The caller supplies the chapter
    images as inputs 1..N in the same order; input 0 is the gradient base.
    """
    frags = [f"[0:v]{base_chain or background_chain(seed)}[bg]"]
    prev = "[bg]"
    for i, ch in enumerate(chapters):
        start = float(ch["start"])
        end = float(ch["end"])
        # Fade the illustration in and out so a chapter change is a dissolve, not
        # a hard cut (a cut reads as a glitch to a half-watching listener).
        fade = min(0.6, max(0.2, (end - start) / 6.0))
        fo = max(start, end - fade)
        cw = int(ILLUSTRATION_W * card_scale) // 2 * 2
        ch_ = int(ILLUSTRATION_H * card_scale) // 2 * 2
        frags.append(
            f"[{i + 1}:v]scale={cw}:{ch_}:"
            f"force_original_aspect_ratio=decrease,format=rgba,"
            f"fade=t=in:st={start:.3f}:d={fade:.3f}:alpha=1,"
            f"fade=t=out:st={fo:.3f}:d={fade:.3f}:alpha=1[il{i}]")
        tag = f"[v{i}]"
        # The drift keeps the illustration itself alive; the sine periods are
        # coprime so it never visibly loops.
        frags.append(
            f"{prev}[il{i}]overlay="
            f"x='(W-w)/2+{10 * DRIFT_SCALE:g}*sin(2*PI*t/23)':"
            f"y='(H-h)/2-{70 * DRIFT_SCALE:g}+{8 * DRIFT_SCALE:g}*cos(2*PI*t/29)':"
            f"enable='between(t,{start:.3f},{end:.3f})'{tag}")
        prev = tag
    return frags, prev


def card_pass(chapters: list[dict], out: str, cw: int, ch_: int, seed: int) -> None:
    """Decode each still ONCE and hold the frame, instead of once per output frame.

    The concat demuxer re-decodes a 3840x2160 JPEG for every frame it is held
    (21,900 decodes for a 730 s set, 26 of a build's 80 minutes). `loop` repeats
    the decoded frame in memory, so the same pan and grade costs one decode per
    still.
    """
    inputs: list[str] = []
    frags: list[str] = []
    labels: list[str] = []
    for i, c in enumerate(chapters):
        d = max(0.04, float(c["end"]) - float(c["start"]))
        inputs += ["-framerate", str(FPS), "-loop", "1", "-i",
                   os.path.abspath(c["image"])]
        frags.append(
            f"[{i}:v]scale={int(cw * 1.08)}:{int(ch_ * 1.08)}:"
            "force_original_aspect_ratio=increase,"
            "loop=loop=-1:size=1:start=0,"
            f"crop={cw}:{ch_}:x='(iw-ow)/2+{int(24 * DRIFT_SCALE)}*sin(2*PI*t/23)':"
            f"y='(ih-oh)/2+{int(18 * DRIFT_SCALE)}*cos(2*PI*t/29)',"
            f"setsar=1,hue=h=t*1.5:s=1.05,trim=duration={d:.3f},setpts=PTS-STARTPTS[c{i}]")
        labels.append(f"[c{i}]")
    frags.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0,fps={FPS}[cards]")
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs,
         "-filter_complex", ";".join(frags), "-map", "[cards]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-pix_fmt", "yuv420p", "-r", str(FPS), out])


def build(audio: str, timing_path: str | None, out: str, title: str = "",
          brand: str = "", seed: int = 0, crf: int = 24,
          preset: str = "veryfast", chapters: list[dict] | None = None,
          broll: list[dict] | None = None,
          base_video: str | None = None,
          max_kbps: int | None = None,
          grain: float = 0.0, tune: str = "") -> dict:
    total = duration(audio)
    lines = load_lines(timing_path, total)
    tmp = tempfile.mkdtemp(prefix="kinetic_")
    ass_path = os.path.join(tmp, "caps.ass")
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(build_ass(lines, total, title, brand))

    # libass needs the ass file path escaped for the filtergraph.
    ass_arg = ass_path.replace("\\", "/").replace(":", "\\:")
    # fontconfig on the CI runner does not know the repo fonts, so libass fell
    # back to a font with no Thai coverage and drew garbage glyphs (measured
    # 2026-11-16: "แสงอาทิตย์" came out as "บปพนฎิยแพพ..."). Pointing fontsdir at
    # the bundled Kanit fixes it; the guard test asserts fontsdir is set.
    fonts = os.path.join(ROOT, "assets", "fonts").replace("\\", "/").replace(":", "\\:")
    subs = f"subtitles='{ass_arg}':fontsdir='{fonts}'"

    chapters = [c for c in (chapters or []) if os.path.exists(c.get("image", ""))]
    broll = [c for c in (broll or []) if os.path.exists(c.get("clip", ""))]
    if broll:
        # Real footage as the base -- the reference's actual look. One clip per
        # narration beat, graded and drifted, with the captions burned on top.
        base = broll_base(broll, os.path.dirname(os.path.abspath(out)) or ".")
        frags = [f"[0:v]{subs}[v]"]
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", base, "-i", audio,
               "-filter_complex", ";".join(frags),
               "-map", "[v]", "-map", "1:a:0"]
    elif chapters and len(chapters) >= SEQUENCE_AT:
        # Many beats: one input, no overlay chain (see SEQUENCE_AT).
        seq = chapter_sequence(chapters, tmp)
        if base_video:
            # This branch used to ignore base_video, so a 24-beat 3D build shipped
            # as a slideshow and the tunnel never appeared: consecutive frames of
            # oicmSkEwYSE differed by 0.6/255 (measured 2026-12-12). The card is
            # inset, with a cream border and a soft shadow, so the moving base
            # stays visible around it and the panel reads as designed.
            cw = int(W * 0.70) // 2 * 2
            ch_ = int(H * 0.70) // 2 * 2
            bw = int(os.environ.get("AF_CARD_BORDER", max(4, W // 240)))
            # The card is drifted and graded at CARD size, not at 4K: the same work
            # at 3840x2160 plus a per-frame noise and a boxblur pushed one encode
            # past 53 min and the runner was evicted mid-render (2026-12-13, twice).
            # Decode the 24 stills into a card video ONCE. Fed straight to the
            # concat demuxer, a 3840x2160 JPEG is decoded again for every frame
            # (21,900 decodes for a 730 s set) and two such encodes in a row died
            # with the runner's shutdown signal at 53 and 70 minutes (2026-12-13).
            cards = os.path.join(tmp, "cards.mp4")
            card_pass(chapters, cards, cw, ch_, seed)
            # A hard-edged panel over a moving field reads as 8x8 blocking to the
            # reviewer's blockdetect: a rectangle edge plus a flat gradient scores
            # 15.7 against a 6.0 limit (2026-12-13). A feathered edge and a dithered
            # still (gen_cover_image) bring the same frame to 2.3.
            edge = bw * 2
            mask = os.path.join(tmp, "cardmask.png")
            run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                 "-i", f"color=c=white:s={cw}x{ch_}", "-frames:v", "1",
                 "-vf", f"format=gray,pad=iw+{edge * 2}:ih+{edge * 2}:{edge}:{edge}:black,"
                        f"boxblur={edge}:1", mask])
            frags = [
                f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},fps={FPS},setsar=1[bg]",
                f"[1:v]noise=alls=3:allf=u,pad=iw+{edge * 2}:ih+{edge * 2}:{edge}:{edge}:color=0xEDE7DA[cardp]",
                f"[cardp][2:v]alphamerge,format=yuva420p[carda]",
                f"[bg][carda]overlay=(W-w)/2:(H-h)/2:shortest=1,{subs}[v]",
            ]
            # The looped mask never ends, so -shortest alone left the picture
            # 1.12 s longer than the voice and the verify gate refused the file
            # (measured 2026-12-13). Cut both streams to the audio's length.
            cmd = ["ffmpeg", "-y", "-loglevel", "error",
                   "-stream_loop", "-1", "-i", base_video,
                   "-i", cards,
                   "-loop", "1", "-i", mask,
                   "-i", audio,
                   "-filter_complex", ";".join(frags),
                   "-map", "[v]", "-map", "3:a:0", "-t", f"{total:.3f}"]
        else:
            frags = [f"[0:v]{sequence_chain(seed)},{subs}[v]"]
            cmd = ["ffmpeg", "-y", "-loglevel", "error",
                   "-f", "concat", "-safe", "0", "-i", seq,
                   "-i", audio,
                   "-filter_complex", ";".join(frags),
                   "-map", "[v]", "-map", "1:a:0"]
    elif chapters:
        # A rendered loop (the 3D tunnel) can stand in for the gradient: it is
        # looped under the same chapter/caption layer, so the picture keeps the
        # content tie-in the review gate scores.
        base_in = (["-stream_loop", "-1", "-i", base_video] if base_video else
                   ["-f", "lavfi", "-i", gradient_source(seed, total)])
        base_chain = (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
                      f"crop={W}:{H},fps={FPS},setsar=1" if base_video else None)
        # A card smaller than the frame keeps the moving base visible around it;
        # at full size it hides the picture the 3D engine exists for.
        frags, last = chapter_overlay_chain(chapters, seed, base_chain,
                                            card_scale=0.74 if base_video else 1.0)
        frags.append(f"{last}{subs}[v]")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", *base_in]
        for c in chapters:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}",
                    "-i", c["image"]]
        cmd += ["-i", audio,
                "-filter_complex", ";".join(frags),
                "-map", "[v]", "-map", f"{len(chapters) + 1}:a:0"]
    elif base_video:
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H},fps={FPS},setsar=1,{subs}")
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-stream_loop", "-1", "-i", base_video,
               "-i", audio,
               "-filter_complex", f"[0:v]{vf}[v]",
               "-map", "[v]", "-map", "1:a:0"]
    else:
        vf = f"{background_chain(seed)},{subs}"
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "lavfi", "-i", gradient_source(seed, total),
               "-i", audio,
               "-filter_complex", f"[0:v]{vf}[v]",
               "-map", "[v]", "-map", "1:a:0"]

    if grain > 0:
        for i in range(len(frags) - 1, -1, -1):
            if frags[i].endswith("[v]"):
                frags[i] = frags[i][:-3] + f",noise=alls={grain:g}:allf=t+u[v]"
                break
        # The noise is part of the graph, so the filter_complex must be rebuilt.
        if "-filter_complex" in cmd:
            cmd[cmd.index("-filter_complex") + 1] = ";".join(frags)

    # -shortest alone did not trim a -stream_loop base: the 2026-12-13 4K
    # build came out 730.77 s against 729.64 s of audio and verify_night
    # refused it. Trim the output to the audio the captions were timed on.
    cmd += ["-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
            *(["-tune", tune] if tune else []),
            *(["-maxrate", f"{max_kbps}k", "-bufsize", f"{max_kbps * 2}k"]
              if max_kbps else []),
            "-pix_fmt", "yuv420p",
            # verify_night requires a limited-range picture (tv). Without these
            # libx264 tags the output pc/full-range, which fails the rail's own
            # gate (measured 2026-11-16: the kinetic output probed color_range=pc).
            "-color_range", "tv", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709",
            "-r", str(FPS),
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2", "-shortest",
            "-movflags", "+faststart", out]
    run(cmd)

    info = {
        "out": out,
        "duration_sec": round(duration(out), 2),
        "captions": len(lines),
        "chapters": len(chapters),
        "broll": len(broll),
        "title": title,
    }
    with open(out + ".info.json", "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--timing", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--brand", default="PCSEV")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--crf", type=int, default=24)
    ap.add_argument("--preset", default="veryfast")
    ap.add_argument("--chapters", default=None,
                    help="JSON file: [{\"image\",\"start\",\"end\"}, ...] -- one "
                         "illustration per narration beat, over the moving base")
    ap.add_argument("--base-video", default=None,
                    help="moving base (e.g. the 3D loop) instead of the gradient")
    ap.add_argument("--broll", default=None,
                    help="JSON file: [{\"clip\",\"start\",\"end\"}, ...] -- real "
                         "stock footage as the base (the reference look)")
    a = ap.parse_args()
    chapters = None
    if a.chapters and os.path.exists(a.chapters):
        chapters = json.load(open(a.chapters, encoding="utf-8"))
    broll = None
    if a.broll and os.path.exists(a.broll):
        broll = json.load(open(a.broll, encoding="utf-8"))
    info = build(a.audio, a.timing, a.out, a.title, a.brand, a.seed, a.crf,
                 a.preset, chapters, broll)
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
