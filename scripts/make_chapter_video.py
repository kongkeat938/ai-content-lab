#!/usr/bin/env python3
"""Turn a long narration track into a video that changes picture per chapter.

The advisor panel (2026-11-07, four camps: gemini-3.5-flash-lite, gemini-3.6-flash,
gemma-4-31b-it, gpt-oss-20b) agreed on the cause of the channel's 5.2% AVD on a
120-minute file: one static card looped for two hours is "visual boredom" and reads
to YouTube as low-effort, reused content. Their ordered fix was a real opening hook,
a shorter file (20-30 min), and a picture that changes as the narration moves from
beat to beat -- not a 24-second loop repeated for hours.

This is the picture half of that fix. Given the per-piece durations that
`make_compilation.py` already records, it renders ONE card per piece, each with a
slow Ken Burns drift and the chapter's own label, and concatenates them so the
screen changes every few minutes while the audio never stops. The loop of the last
card bounds nothing; the track's own length does.

Usage:
    python3 scripts/make_chapter_video.py --audio compilation.mp3 \
        --info compilation.mp3.info.json --images art_dir \
        --out video.mp4 --title "ปรัชญาชีวิต"

`--images` holds one source image per piece, named `NN_<piece>.jpg` to match the
`NN_<piece>.txt` the compilation was built from; a missing one falls back to the
first image so a build never fails for want of art.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import encode_budget  # noqa: E402
import make_poster  # noqa: E402
import sense  # noqa: E402

W, H = 3840, 2160      # 4K (K, 2026-11-23)
FPS = 25
TP_CEILING = -3.0
TP_MARGIN = 0.1
TP_TRIES = 3
# How long the first card holds before the drift visibly starts, and how long a
# crossfade runs between cards. A hard cut reads as a glitch to a listener who is
# half-watching; a 1.5 s dissolve reads as a scene change.
XFADE = 1.5
# Cap on the number of cards in one xfade chain. A 120-minute sleep file would need
# ~130 one-per-piece cards; grouping them keeps a picture change every few minutes
# (the panel's guidance) without an unbounded filter chain on CI.
MAX_CARDS = 30
# Longest a single card may stay on screen once the bed carries the tail: the
# review gate refused a file where one card held 4.6 min (2026-12-14), and the
# 90-minute builds that passed changed the picture about every 3 min.
MAX_CARD_SEC = 180.0
# Streams per xfade filtergraph. Measured 2026-11-28 on a 16 GB runner: 2 inputs
# peak at 2.1 GB, 8 at 4.6 GB (+0.41 GB per 4K input), so a single 30-input chain
# needs ~14 GB -- the 30-min build reached 15.9 GB, 83 MB available, then exited
# 143 at the runner's shutdown. Above this many inputs the merge runs in passes.
MAX_XFADE_INPUTS = 6
# A GitHub Release caps one file at 2 GB, and the publish rail downloads the file
# from there. Measured 2026-12-05 on the live uploads: a 4K card built at 1920x1080
# and blown up 2x encoded to 1.7-2.2 Mbps (0.84 GB for 90 min) -- and YouTube never
# offers 2160p for it, which is exactly K's "4K ไม่เห็นมีเลย". Native 4K cards cost
# ~3.3 Mbps at the same CRF, so the CRF is chosen from a measured probe so the
# finished file still fits.
SIZE_LIMIT_GB = encode_budget.SIZE_LIMIT_GB
RELEASE_MAX_GB = 1.95         # same as build_night.RELEASE_MAX_GB: refuse above this
# Measured 2026-12-08 on a native 4K card, 10 s, PSNR/SSIM vs a lossless reference:
# veryfast/crf22 = 44.70 dB, medium/crf24 = 44.90, medium/crf23+aq-mode=3 = 46.12
# (+1.4 dB, +59% bytes), slow adds 0.16 dB for +44% time. The preset and the aq mode
# are part of the picture standard, and above CRF 24 a 4K gradient reads soft.
# The 2 GB Release cap is harder than that preference: measured 2026-12-13, a
# 90-min native-4K file at CRF 24 was 2.16 GB and the upload failed with HTTP 422.
# The ladder therefore continues past 24; choose_crf stops at the first rung that fits.
# Measured 2026-12-14: with the card moving, a 95-min voice track (a 90-min ask rounds
# up to whole cycles) projected 2.02 GB at CRF 28 and the build refused before the
# render. The cap is harder than the softness preference, and CRF 29-30 still have to
# clear the 1500 kbps floor and the banding/sharpness gates at verify.
CRF_CHOICES = (20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30)
X264_EXTRA = ["-x264-params", "aq-mode=3"]   # biases bits into dark flat gradients: banding
# The level of the rate model: every card is measured at this CRF, and one card is
# measured across the ladder to get the curve between rungs.
BASE_CRF = 24
CARD_SCALE = W / 1920          # render cards at the video's own size
# The 2026-12-13 night build measured contrast 18 (p5..p95) on the finished
# 90-min file; av_quality refuses below 40. The poster's heavy vignette and the
# dark source art need a measured lift at the card, not a guess at upload time.
# Measured 2026-12-14 on a 2688x1512 procedural card, 6 s at CRF 20, 3840x2160:
# the old gamma=1.5 stretch left 3.4% of a column in flat runs >= 12 px and the review
# gate refused a shipped build for "flat steps over 87% of the sky". A gentler stretch
# plus gradfun and a light temporal grain brings that to 1.4% for +27% bitrate, and the
# grain also gives a still card something to change frame to frame.
CARD_GRADE = ("eq=gamma=1.15:contrast=1.12:brightness=0.02,"
              "gradfun=radius=24:strength=1.0,noise=alls=2:allf=t")

# How a card moves. Measured 2026-12-14 on a real 4K card: the old push (18% in the
# first 40 s, then a 5% drift) moved 0.17% a second and the review gate refused the
# shipped 58-minute file -- "a still picture all through the clip" -- while the motion
# meter read mean_diff 0.62. A 35% zoom that reverses every 30 s, with the crop also
# sliding sideways, measures mean_diff 7.0-8.5 across a 90 s card (the Shorts that pass
# sit at 9-30), and the reversal keeps one card from reading as a single slow drift.
MOTION_CYCLE = 30.0
MOTION_RANGE = 0.35
MOTION_SCALE = 1.0 + MOTION_RANGE   # the widest crop is still native 4K


def card_motion(index: int, fps: int = FPS) -> str:
    """The scale+zoompan pair for one card; callers append CARD_GRADE."""
    cycle = max(1, int(MOTION_CYCLE * fps))
    phase = "0" if index % 2 == 0 else "PI/2"
    z = f"1.0+{MOTION_RANGE}*abs(sin(PI*on/{cycle}+{phase}))"
    x = f"(iw-iw/zoom)*(0.5+0.45*sin(PI*on/{int(cycle * 1.5)}+{phase}))"
    return (f"scale={int(W * MOTION_SCALE)}:{int(H * MOTION_SCALE)},"
            f"zoompan=z='{z}':d=1:x='{x}':y='(ih-ih/zoom)/2':s={W}x{H}:fps={fps}")


# Measured on the shipped genx 87-min file (2026-12-15), 40 s windows at 300/2400/4800 s:
# real cards move 3.75, 1.77 and 3.62, and the slowest 10 s window is 1.32; a held still
# is 0.00 and the file the review gate refused as "ภาพนิ่งค้างตลอดทั้งคลิป" was 0.62.
# 1.0 sits between the still and the slowest real card, so a still cannot pass and a
# low-texture card is not refused for being calm.
MOTION_FLOOR = 1.0


def motion_gate(card: str, zoom: str, tmp: str, secs: float = 8.0) -> float:
    """Render a few seconds of the real card chain and measure how much it moves.

    The build's verify measured loudness, peak, bitrate and size -- never whether the
    picture moves -- so a still card cost five hours of render and was refused by the
    review gate afterwards (2026-12-14). This measures the chain the render will use,
    before the render, in under a minute.
    """
    out = os.path.join(tmp, "motion_gate.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", card,
         "-vf", f"fps={FPS},{zoom},format=yuv420p", "-t", str(secs),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
         "-pix_fmt", "yuv420p", out])
    moved = float(sense.movement(out, secs)["mean_diff"])
    os.remove(out)
    return moved


def grade_still(src: str, dst: str) -> None:
    """Bake CARD_GRADE into the still instead of running it on every frame.

    Measured 2026-12-14 on a real 4K card, 30 s at crf 24/medium: the per-frame
    eq+gradfun+noise chain encodes at 0.31x realtime, the same filters applied once
    to the still at 0.59x -- and the picture is the same (banding 0.82 vs 0.87,
    frame change 3.97 vs 3.96). That 1.9x is what the 90-min builds needed: with the
    per-frame chain the 12-14 genx and night runs ran past the 330-min job wall.
    """
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", src,
         "-vf", f"{CARD_GRADE},format=yuv420p", "-q:v", "2", dst])


def graded(path: str, tmp: str) -> str:
    """The graded copy of a card, written once per build."""
    stem = os.path.splitext(os.path.basename(path))[0]
    dst = os.path.join(tmp, f"graded_{stem}.jpg")
    if not os.path.exists(dst):
        grade_still(path, dst)
    return dst


def choose_crf(probe, total_secs: float, limit_gb: float = SIZE_LIMIT_GB,
               choices=CRF_CHOICES) -> tuple[int, float]:
    """Lowest CRF whose projected full-length file still fits the Release cap.

    `probe(crf)` returns bytes-per-second measured on short encodes, so the
    decision costs minutes instead of a second full render. The size test carries
    SIZE_SAFETY (5% over) because a file that lands above the projection is refused
    at the upload, while the rate floor test carries MODEL_SAFETY (5% under) because
    a projection under the floor would refuse good art before the render.
    """
    best = (choices[0], float("inf"))
    for crf in choices:
        rate = float(probe(crf)) * encode_budget.SIZE_SAFETY
        best = (crf, rate * total_secs / 1e9)
        if best[1] <= limit_gb:
            return best
    return best


def fits_minutes(projected_gb: float, total_secs: float,
                 cap_gb: float = RELEASE_MAX_GB) -> int:
    """Longest whole minute whose projection lands under the Release cap.

    Derived from the ONE projection the refusal is about. Re-probing here measured
    the card a second time and the grade's noise moved the answer, so the advice
    named a length longer than the one just refused -- measured 2026-12-14: "95 min
    at CRF 28 projects 2.02 GB ... at most 96 min fits -- rebuild with --minutes 96".
    """
    if projected_gb <= 0 or total_secs <= 0:
        return 0
    return max(1, int((total_secs / 60.0) * (cap_gb / projected_gb)))


def probe_rate(card: str, crf: int, tmp: str, secs: float = 6.0) -> float:
    """Bytes per second of a short encode of one card at `crf`."""
    out = os.path.join(tmp, f"probe_{os.path.basename(card)}_{crf}.mp4")
    # The probe must measure the chain the timeline actually encodes (graded still +
    # move), or the projection describes a pipeline that no longer exists.
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", graded(card, tmp),
         "-vf", f"fps={FPS},{card_motion(0)},format=yuv420p",
         "-t", str(secs), "-r", str(FPS), "-an",
         "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), *X264_EXTRA,
         "-pix_fmt", "yuv420p", out])
    size = os.path.getsize(out)
    os.remove(out)
    return size / secs


def rate_model(cards: list, tmp: str):
    """A rate(crf) for the WHOLE timeline, measured before the render.

    The level comes from every card (four cards of one style measured 1298..3133
    kbps at one CRF on 2026-12-14, so the first card alone was off by 2.4x); the
    curve between rungs comes from one card, which is what makes the estimate
    affordable.
    """
    curve = {crf: probe_rate(cards[0], crf, tmp) for crf in CRF_CHOICES}
    rates = [curve[BASE_CRF]] + [probe_rate(c, BASE_CRF, tmp) for c in cards[1:]]
    level = sum(rates) / len(rates)
    return lambda crf: level * curve[crf] / curve[BASE_CRF]


def run(cmd: list) -> None:
    # stdin=DEVNULL: ffmpeg reads stdin for its interactive keys and a terminal there
    # leaves the render waiting on a keypress (SIGTTIN), which hangs the build.
    subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL)


def duration(path: str) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def true_peak(path: str) -> float:
    """Measure the true peak of the finished file, in dBFS.

    Read from the *finished* file, not the intermediate: AAC overshoots the mp3 it
    was encoded from, so the mp3's own measurement does not describe what ships.
    """
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path,
         "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    tail = out.split("Summary:")[-1]
    m = re.search(r"Peak:\s*(-?\d+\.\d+)\s*dBFS", tail)
    return float(m.group(1)) if m else float("nan")


def piece_boundaries(info: dict) -> list[tuple[str, float]]:
    """(piece name, seconds) for every repetition, in playback order.

    `make_compilation` records each piece's duration once and a cycle count; the
    sequence is each cycle rotated by its index (see sequence_to_length), so this
    reproduces that order to know where each card starts and ends.
    """
    pieces = info.get("pieces") or []
    if not pieces:
        return []
    hook = info.get("hook")
    out: list[tuple[str, float]] = []
    if hook and float(hook.get("duration_sec") or 0.0) > 0:
        out.append((hook.get("name") or "00_hook", float(hook["duration_sec"])))
    cycles = int(info.get("cycles") or 1)
    n = len(pieces)
    for c in range(cycles):
        r = c % n
        for p in pieces[r:] + pieces[:r]:
            out.append((p["name"], float(p.get("duration_sec") or 0.0)))
    return out


def coalesce(segs: list[tuple[str, float]], max_cards: int) -> list[tuple[str, float]]:
    """Merge consecutive pieces until there are at most `max_cards` of them.

    A 120-minute file built one-card-per-piece would need ~130 cards, and a single
    xfade chain that long is both slow and memory-heavy on CI. The panel's guidance
    was a picture change every 3-5 minutes, so grouping pieces up to a card ceiling
    is the intended shape for a long sleep file, not a compromise. A short file
    stays one card per piece because it never reaches the ceiling.
    """
    if max_cards <= 0 or len(segs) <= max_cards:
        return segs
    group = (len(segs) + max_cards - 1) // max_cards
    out: list[tuple[str, float]] = []
    for i in range(0, len(segs), group):
        chunk = segs[i:i + group]
        out.append((chunk[0][0], sum(d for _, d in chunk)))
    return out


def fill_to_audio(segs: list[tuple[str, float]], adur: float,
                  max_cards: int = MAX_CARDS) -> list[tuple[str, float]]:
    """Lay the cards out over the whole audio track, not just the narration.

    Measured 2026-12-17: the bed now carries the target length while the pieces
    last one narration pass, so a 90-minute build had a 10-minute picture; the
    `-shortest` mux then cut the file to 609 s (and its first ten minutes, which
    are voice-heavy, measured -11.0 LUFS).

    The tail is not handed to the last card: one card held for 80 minutes is the
    "still picture" the review gate refused on 2026-12-14 (24 cards left one on
    screen 4.6 min). The cards are cycled instead, so the picture changes every
    `MAX_CARD_SEC` at most, exactly like the 30-card 90-minute builds that passed.
    """
    if not segs:
        return segs
    total = sum(d for _, d in segs)
    if adur - total <= 0.05:
        return list(segs)
    n = min(max_cards, max(len(segs), math.ceil(adur / MAX_CARD_SEC)))
    each = adur / n
    return [(segs[i % len(segs)][0], each) for i in range(n)]


THAI = re.compile(r"[\u0e00-\u0e7f]")


def label_for(name: str, content: str | None = None, limit: int = 44) -> str:
    """A Thai chapter label taken from the piece's own first sentence.

    The old label was the file stem with the underscores swapped for spaces, so a
    card read `02 body` -- the vision reviewer refused two genx clips for it
    (2026-12-27: "มีข้อความ Debug หลุดมาซ้อนทับบนหน้าจอ"). A slug is not a label:
    with no Thai text to draw, draw nothing.
    """
    if not content:
        return ""
    stem = os.path.splitext(os.path.basename(name))[0]
    path = os.path.join(content, stem + ".txt")
    try:
        with open(path, encoding="utf-8") as fh:
            text = " ".join(fh.read().split())
    except OSError:
        return ""
    if not THAI.search(text):
        return ""
    sentence = re.split(r"(?<=[.!?\u0e2f])\s|\n", text)[0]
    if len(sentence) > limit:
        cut = sentence[:limit]
        space = cut.rfind(" ")
        sentence = cut[:space] if space > limit // 2 else cut
    return sentence.strip()


def find_image(images: str, name: str, fallback: str) -> str:
    stem = os.path.splitext(os.path.basename(name))[0]
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        p = os.path.join(images, stem + ext)
        if os.path.exists(p):
            return p
    return fallback


def ensure_image(images: str, name: str, style: str, prompt: str) -> str:
    """The image for a piece, generated on the spot if the caller supplied none.

    `build_night --chapters` pre-generates one image per piece, but the renderer
    must also work standalone -- so a missing file is generated here rather than
    failing the build for want of art.
    """
    stem = os.path.splitext(os.path.basename(name))[0]
    dst = os.path.join(images, stem + ".jpg")
    if os.path.exists(dst):
        return dst
    os.makedirs(images, exist_ok=True)
    seed = int(hashlib.sha256(stem.encode()).hexdigest()[:8], 16)
    # Ask for the card's own size: a 1280x720 still is a 3x upscale at 4K, and the
    # generator redraws procedurally rather than hand back something smaller.
    subprocess.run([sys.executable, os.path.join(HERE, "gen_cover_image.py"),
                    "--out", dst, "--style", style, "--seed", str(seed),
                    "--prompt", prompt, "--width", str(W), "--height", str(H),
                    "--min-width", str(W), "--min-height", str(H)],
                   check=True, capture_output=True)
    return dst


def group_sizes(n: int, max_inputs: int = MAX_XFADE_INPUTS) -> list[int]:
    """How many cards each merge pass carries.

    At most `max_inputs` 4K streams per filtergraph (memory), and never a group of
    one -- a lone card would need an encode pass of its own for nothing.
    """
    if n <= 0:
        return []
    if max_inputs < 2:
        raise ValueError("an xfade needs at least two inputs")
    sizes, left = [], n
    while left:
        k = min(max_inputs, left)
        if left - k == 1:
            k += 1
        sizes.append(k)
        left -= k
    return sizes


IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")


def _xfade_pass(parts: list, durs: list, fade: float, dst: str, crf: int,
                zooms: list | None = None) -> None:
    """One ffmpeg pass: draw, pan and dissolve this group, encode once.

    A part may be a card image (looped and given its Ken Burns move here) or an
    already-encoded clip. Images are what a long build uses: see merge_clips.
    """
    inputs, filters = [], []
    prev = "[v0]"
    for i, p in enumerate(parts):
        is_img = str(p).lower().endswith(IMG_EXT)
        length = float(durs[i]) + (fade if i < len(parts) - 1 else 0.0)
        if is_img:
            inputs += ["-loop", "1", "-t", f"{length:.3f}", "-i", p]
            move = zooms[i] if zooms else "zoompan=z='1.0':d=1"
            filters.append(f"[{i}:v]fps={FPS},{move},format=yuv420p[v{i}]")
        else:
            inputs += ["-i", p]
            filters.append(f"[{i}:v]format=yuv420p[v{i}]")
    offset = 0.0
    for i in range(1, len(parts)):
        offset += float(durs[i - 1])
        tag = f"[x{i}]"
        filters.append(f"{prev}[v{i}]xfade=transition=fade:duration={fade}:"
                       f"offset={offset:.3f}{tag}")
        prev = tag
    filters.append(f"{prev}null[out]")
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs,
         "-filter_complex", ";".join(filters), "-map", "[out]",
         "-t", f"{sum(float(d) for d in durs):.3f}",
         "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), *X264_EXTRA,
         "-color_range", "tv", "-colorspace", "bt709",
         "-color_primaries", "bt709", "-color_trc", "bt709",
         "-pix_fmt", "yuv420p", dst])


def _concat(parts: list, dst: str) -> None:
    """Join finished groups without touching the picture (`-c copy`)."""
    lst = dst + ".txt"
    with open(lst, "w", encoding="utf-8") as fh:
        fh.write("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", lst, "-c", "copy", dst])


def merge_clips(clips: list, durs: list, fade: float, tmp: str, crf: int,
                max_inputs: int = MAX_XFADE_INPUTS, zooms: list | None = None) -> str:
    """Dissolve the cards in groups of at most `max_inputs`, then join the groups.

    Measured 2026-12-12 on a 4-core runner: 4K x264 at `medium` runs at 0.44x
    realtime and a zoompan costs ~20% more, so ONE pass over a 90-min timeline is
    ~215 min. The old merge re-encoded the whole timeline once per xfade level --
    three passes, ~7 h -- and every long rail was cancelled at the 330-min wall
    (genx 12-09/10/11, dharma night-compilation 12-08..12-11): no long-form went
    out for five days. Groups are joined with `-c copy`, so the picture is encoded
    exactly once and a group boundary is a cut between two cards.
    """
    if not clips:
        raise ValueError("nothing to merge")
    if max_inputs < 2:
        raise ValueError("an xfade needs at least two inputs")
    if len(clips) == 1:
        src = clips[0]
        if str(src).lower().endswith(IMG_EXT):
            raise ValueError("a single card still needs its own encode pass")
        dst = os.path.join(tmp, "picture.mp4")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-c:v", "copy",
             "-an", dst])
        return dst
    groups, i = [], 0
    for k in group_sizes(len(clips), max_inputs):
        groups.append((clips[i:i + k], [float(d) for d in durs[i:i + k]],
                       (zooms[i:i + k] if zooms else None)))
        i += k
    outs = []
    for gi, (gc, gd, gz) in enumerate(groups):
        dst = os.path.join(tmp, f"mix_{gi:03d}.mp4")
        _xfade_pass(gc, gd, fade, dst, crf, gz)
        outs.append(dst)
    if len(outs) == 1:
        return outs[0]
    dst = os.path.join(tmp, "picture.mp4")
    _concat(outs, dst)
    return dst


def build(audio: str, info: dict, images: str, out: str, title: str,
          subtitle: str = "", fade: float = XFADE, style: str = "dharma",
          prompt: str = "", max_cards: int = MAX_CARDS,
          content: str | None = None) -> dict:
    segs = coalesce(piece_boundaries(info), max_cards)
    if not segs:
        raise SystemExit("info has no pieces; cannot lay out chapters")
    adur = duration(audio)
    segs = fill_to_audio(segs, adur)
    tmp = tempfile.mkdtemp(prefix="chapvid_")
    try:
        first = ensure_image(images, segs[0][0], style, prompt)
        cover = os.path.join(tmp, "cover.jpg")
        make_poster.build(first, cover, title, subtitle, 3)

        # One Ken Burns clip per piece, sized to that piece's own duration plus a
        # little room so the xfade overlap does not shorten the whole timeline.
        total_secs = sum(d for _, d in segs)

        cards: list[str] = []
        zooms: list[str] = []
        for i, (name, dur) in enumerate(segs):
            src = ensure_image(images, name, style, prompt)
            card = os.path.join(tmp, f"card_{i:03d}.jpg")
            make_poster.build(src, card, title, subtitle, i,
                              chapter=label_for(name, content), scale=CARD_SCALE,
                              require_native=True)
            cards.append(graded(card, tmp))
            zooms.append(card_motion(i))

        # Measure the WHOLE timeline before the render, not one card: every card at
        # BASE_CRF gives the level, one card across the ladder gives the curve. The
        # first card alone was 2.4x off on 2026-12-14 and cost a 4.5 h render that
        # the verifier then refused (1187 kbps).
        moved = motion_gate(cards[0], zooms[0], tmp)
        print(f"  card motion {moved:.2f} (floor {MOTION_FLOOR})", file=sys.stderr)
        if moved < MOTION_FLOOR:
            raise SystemExit(
                f"the card moves {moved:.2f}, under the {MOTION_FLOOR} floor: the review "
                f"gate would refuse this file as a still picture after the render. "
                f"Refused before it.")

        probe = rate_model(cards, tmp)
        crf, projected_gb = choose_crf(probe, total_secs)
        projected_kbps = encode_budget.kbps_of(probe(crf)) * encode_budget.MODEL_SAFETY
        print(f"  card crf {crf}, {projected_kbps:.0f} kbps, projected {projected_gb:.2f} GB "
              f"(limit {SIZE_LIMIT_GB:.2f})", file=sys.stderr)
        if projected_gb > RELEASE_MAX_GB:
            # A file over the Release cap cannot be published at all: the 2026-12-13
            # 90-min build spent 5 h on 2.26 GB and died at the upload with HTTP 422.
            # One measurement, one answer: the advice comes from the projection the
            # refusal is about, never from a second probe (2026-12-14: re-probing
            # advised "96 min" for a 95-min build it had just refused).
            fits_min = fits_minutes(projected_gb, total_secs)
            raise SystemExit(
                f"{total_secs / 60:.0f} min at CRF {crf} projects {projected_gb:.2f} GB, over the "
                f"{RELEASE_MAX_GB:.2f} GB the Release holds; at this picture standard at most "
                f"{fits_min} min fits -- rebuild with --minutes {fits_min}")
        if projected_kbps < encode_budget.BUILD_FLOOR_KBPS:
            # Refuse here, not after the render: the cards cannot carry 4K detail.
            raise SystemExit(
                f"the cards project {projected_kbps:.0f} kbps at CRF {crf} "
                f"({encode_budget.MODEL_SAFETY:.2f}x the probe, measured), under the "
                f"{encode_budget.BUILD_FLOOR_KBPS:.0f} kbps the verifier requires -- the art "
                f"is too flat to read as 4K detail. Refused before the render.")

        # xfade chains the cards; the audio is muxed in a second pass so a long
        # chain never re-encodes the narration. Long chains go through
        # merge_clips, which keeps each filtergraph to MAX_XFADE_INPUTS streams.
        if len(cards) == 1:
            one = os.path.join(tmp, "picture.mp4")
            run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", cards[0],
                 "-vf", f"fps={FPS},{zooms[0]},format=yuv420p",
                 "-t", f"{max(2.0, segs[0][1]):.3f}", "-r", str(FPS),
                 "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
                 *X264_EXTRA, "-pix_fmt", "yuv420p", one])
            pic = one
        else:
            sizes = group_sizes(len(cards))
            print(f"  xfade {len(cards)} card(s) in {len(sizes)} pass(es) of at most "
                  f"{max(sizes)}, then joined with -c copy", file=sys.stderr)
            pic = merge_clips(cards, [d for _, d in segs], fade, tmp, crf,
                              zooms=zooms)

        def encode(dst: str, gain_db: float = 0.0) -> None:
            # A clean loop is the strongest watch-time lever measured on these
            # channels: the top clips show averageViewPercentage > 100%. Fading the
            # tail to silence makes end->start seamless for a replay.
            # The fade-IN is only 1 s: the spoken hook is the panel's #1 retention
            # lever and a 4 s fade buried its first syllables (measured 2026-11-12:
            # 71% leave a 120-min file within 2 min). A 120-min file is rarely
            # replayed, so the loop seam does not need a long fade-in.
            fo = max(0.0, adur - 8.0)
            chain = f"afade=t=in:st=0:d=1,afade=t=out:st={fo:.3f}:d=8"
            af = f"volume={gain_db:.2f}dB,{chain}" if gain_db else chain
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", pic, "-i", audio,
                 "-map", "0:v", "-map", "1:a", "-t", f"{adur:.3f}", "-shortest",
                 "-af", af, "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
                 "-movflags", "+faststart", dst])

        ceiling = TP_CEILING - TP_MARGIN
        gain = 0.0
        for _ in range(TP_TRIES):
            encode(out, gain)
            peak = true_peak(out)
            if not (peak > ceiling):
                break
            gain += (ceiling - peak)
            print(f"  true peak {peak:.2f} > {ceiling:.2f} dBFS; "
                  f"re-encoding at {gain:+.2f} dB", file=sys.stderr)

        info_out = {"out": out, "duration_sec": round(duration(out), 2),
                    "video": f"{W}x{H}", "fps": FPS, "chapters": len(segs),
                    "card_scale": CARD_SCALE, "crf": crf,
                    "motion_mean_diff": round(moved, 2), "motion_floor": MOTION_FLOOR,
                    "projected_kbps": round(projected_kbps),
                    "projected_gb": round(projected_gb, 2),
                    "file_gb": round(os.path.getsize(out) / 1e9, 2),
                    "chapter_seconds": [round(d, 2) for _, d in segs],
                    "true_peak_dbfs": peak, "audio_gain_db": round(gain, 2)}
        json.dump(info_out, open(out + ".info.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        return info_out
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--info", required=True, help="compilation.mp3.info.json")
    ap.add_argument("--images", required=True, help="directory of per-piece images")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--style", default="dharma", help="house style for missing art")
    ap.add_argument("--prompt", default="", help="subject for missing art (English)")
    ap.add_argument("--max-cards", type=int, default=MAX_CARDS,
                    help="cap on chapter cards (long files group pieces)")
    ap.add_argument("--fade", type=float, default=XFADE)
    ap.add_argument("--content", default=None,
                    help="directory of NN_name.txt pieces (source of the Thai labels)")
    a = ap.parse_args()
    info = json.load(open(a.info, encoding="utf-8"))
    print(json.dumps(build(a.audio, info, a.images, a.out, a.title, a.subtitle,
                           a.fade, a.style, a.prompt, a.max_cards, a.content),
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
