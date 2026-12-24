#!/usr/bin/env python3
"""Build a vertical Short (1080x1920) from a script: voice, captions, and a slow
ken-burns backdrop -- free tools only.

Shorts are the reach engine: they get shown to people who do not know the
channel, and each one points at a long video. The long video is what collects the
watch hours the Partner Programme counts, so the funnel is Short -> long, and
this script makes the Short.

    python3 scripts/make_short.py --scripts content/ch2_shorts/scripts.json \
        --out-dir work/ch2_shorts --index 01

Input shape (written by Gemini, see content/ch2_shorts/scripts.json):
    {"id": "01", "hook": "...", "lines": ["...", ...], "cta": "..."}

The hook is spoken first and shown big; the CTA is appended as the last line, so
every Short ends asking for the follow. Numbers must already be Thai words --
edge-tts has no Thai number dictionary and would read a digit wrong.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import math
import os
import subprocess
import sys
import time
import urllib.request

import edge_tts
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import short_standard as std  # noqa: E402  (needs HERE on sys.path first)
import thai_text  # noqa: E402  -- the one Thai line breaker
import upload_gate  # noqa: E402  -- the perceptual duplicate check
FONTS = os.path.join(ROOT, "assets", "fonts")
VOICE = "th-TH-NiwatNeural"      # calm male narrator, the channel's voice
# The changed delivery a withheld channel comes back with (2026-11-10). The recovery
# has to sound different, so a stalled channel's probe clip changes pace instead of
# voice: K (2026-12-19) allows male voices only, and Thai edge-tts has exactly one.
VOICE_ALT = VOICE
RATE_ALT = "-30%"
# A slower read: the niche's winners run about a minute, and a slow read holds a
# sleepy listener better than a clipped one.
RATE = "-15%"
# K (2026-11-23): "ต้อง 4k เท่านั้นถึงอัพขึ้นได้" -- a Short is 4K vertical, 2160x3840.
W, H = 2160, 3840
GOLD = (245, 199, 90)
WHITE = (250, 250, 252)
# House targets (see docs/RECIPE.md): -14 LUFS integrated, true peak <= -3 dBFS.
LUFS, TP = -14, -3.0
COMP_TH, COMP_RATIO = "-24dB", 6
# The ceiling the WAV must reach is NOT the house -3 dBTP: the upload gate holds a
# file at LOUD_TP+TP_TOL (-2.5 dBTP) and the AAC mux raises the true peak again
# (measured up to +0.30 dB over 20 runs, 2026-11-20), so a WAV that just meets -3.0
# can still be held at upload time. Both numbers are read from the gate and from
# that measurement -- tightening this must never be done by loosening the gate.
GATE_TP_CEIL = std.LOUD_TP + std.TP_TOL
AAC_MUX_MARGIN = 0.35           # measured max +0.30 dB, rounded up
TP_WAV = GATE_TP_CEIL - AAC_MUX_MARGIN
# A bed eats the headroom loudnorm needs to reach -14 LUFS in linear mode. This
# was a fixed +2 dB from 2026-11-07, when bed_gain() was a fixed 0.18 that left
# the mix far below target. bed_gain() now places the bed ~11 LU under the voice
# (2026-11-09), so the mix already sits at voice level and loudnorm reaches -14
# on its own; the +2 dB double-counted and overshot to ~-12.8 LUFS (measured
# 2026-11-18: bed path -12.8, no-bed -14.1), which the Shorts gate then HELD.
# The bed path is no longer boosted; normalise() pins the result to target and
# corrects once if it still misses.
# How far under the voice the bed sits. Measured 2026-11-09: the old fixed 0.18
# (-14.9 dB) put a -22 LUFS bed at -36.9 LUFS -- ~16 LU below the voice, i.e.
# effectively silent, which is why the owner could not hear the music at all.
# Target the bed ~11 LU under the voice, computed from each file's own loudness so
# a quiet bed and a loud bed land the same. Clamped so a very quiet file is not
# blown up into hiss.
BED_UNDER_VOICE_DB = 11.0
BED_GAIN_MIN, BED_GAIN_MAX = 0.05, 0.60
# Where a mid-clip CTA sits, as a fraction of the story lines. 0.6 lands it just
# past the peak but before the wind-down, which is where a five-advisor panel put
# it for ch4 (2026-11-09). See build().
CTA_MID_RATIO = 0.6


def bed_gain(music: str, voice_lufs: float) -> float:
    bed_lufs = measure_audio(music)
    if bed_lufs is None:
        return 0.18
    gain = 10 ** ((voice_lufs - BED_UNDER_VOICE_DB - bed_lufs) / 20.0)
    return max(BED_GAIN_MIN, min(BED_GAIN_MAX, gain))


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def run(cmd: list) -> None:
    subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL)


def measure_audio(path: str) -> float | None:
    """Integrated loudness (LUFS) of a file, or None if it cannot be read."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path,
                        "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    for line in r.stderr.splitlines():
        if "I:" in line and "LUFS" in line:
            try:
                return float(line.split("I:")[1].split("LUFS")[0].strip())
            except ValueError:
                return None
    return None


def measure_loudness(path: str) -> tuple[float | None, float | None]:
    """(integrated LUFS, true peak dBFS) of a file, each None if unreadable."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path,
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    i = tp = None
    for line in r.stderr.splitlines():
        if "I:" in line and "LUFS" in line:
            try:
                i = float(line.split("I:")[1].split("LUFS")[0].strip())
            except ValueError:
                pass
        if "Peak:" in line and "dBFS" in line:
            try:
                tp = float(line.split("Peak:")[1].split("dBFS")[0].strip())
            except ValueError:
                pass
    return i, tp


async def _synth(text: str, out: str, voice: str, rate: str = RATE) -> None:
    await edge_tts.Communicate(text, voice, rate=rate).save(out)
    if not (os.path.exists(out) and os.path.getsize(out) > 0):
        raise RuntimeError("empty file")


async def speak(text: str, out: str, voice: str = VOICE, rate: str = RATE) -> None:
    """Synthesise the line, retrying a dropped connection.

    edge-tts occasionally returns NoAudioReceived on a line that works on the
    next try (observed in CI on 2026-11-03, which failed a whole build). It is a
    transient socket fault, not bad input, so retry rather than lose the clip.

    Measured 2026-11-13: the alternate voice (VOICE_ALT, the stalled-channel
    probe) returned NoAudioReceived on EVERY attempt for a given text while the
    house voice synthesised the same text fine -- a per-voice refusal, not a
    socket blip, so retrying the same voice cannot recover it and the whole
    publish step failed (issues on ch4). After the retries the house voice is
    tried as a fallback, so a clip is never lost; the probe's audible change is
    given up only on the rare lines the alt voice refuses.
    """
    last = None
    for attempt in range(4):
        try:
            await _synth(text, out, voice, rate)
            return
        except Exception as exc:            # noqa: BLE001 -- the point is to swallow any TTS fault
            last = exc
        await asyncio.sleep(2 * (attempt + 1))
    if voice != VOICE:
        for attempt in range(2):
            try:
                await _synth(text, out, VOICE, rate)
                print(f"  voice {voice} returned no audio; fell back to {VOICE}")
                return
            except Exception as exc:        # noqa: BLE001
                last = exc
            await asyncio.sleep(2 * (attempt + 1))
    raise RuntimeError(f"TTS failed after 4 tries: {last}")


def duration(path: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True,
                       check=True, stdin=subprocess.DEVNULL)
    return float(r.stdout.strip())


def backdrop(out: str, art: str | None) -> None:
    """A calm 1080x1920 frame. Uses channel art when given, else a gradient.

    The owner asked for a brighter frame (2026-11-07): the earlier cut softened
    and darkened the photo so hard that the screen read as black on a phone, and
    measured, 7 of the 30 art stills are dark to begin with (mean luminance 22-58
    against 114-189 for the rest). So the photo is auto-levelled to a target
    brightness first -- a fixed multiplier cannot lift a dark still without
    blowing out a bright one -- then lightly softened and scrimmed from the
    bottom only, so the image stays visible while captions sit on a dark strip.
    """
    from PIL import ImageEnhance, ImageFilter
    TARGET = 88.0
    if art and os.path.exists(art):
        im = Image.open(art).convert("RGB")
        r = max(W / im.width, H / im.height)
        im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
        left = (im.width - W) // 2
        top = (im.height - H) // 2
        im = im.crop((left, top, left + W, top + H))
        im = im.filter(ImageFilter.GaussianBlur(1))
        lum = im.convert("L")
        mean = sum(lum.histogram()[i] * i for i in range(256)) / (W * H)
        if mean < TARGET:
            # Gamma lifts the shadows of a dark still without clipping a bright
            # one the way a straight brightness multiply does.
            gamma = 1.0 + min(1.2, (TARGET - mean) / TARGET * 1.6)
            lut = [min(255, int(255 * (i / 255) ** (1 / gamma))) for i in range(256)]
            im = im.point(lut * 3)
        # 120 was the 2026-11-07 fix for "reads as black on a phone", but at that
        # level every generated picture flattened into beige fog (seen on a 4K
        # frame, 2026-12-05). 88 stays clearly visible and keeps the structure.
        im = ImageEnhance.Color(im).enhance(1.18)
    else:
        im = Image.new("RGB", (W, H), (26, 40, 72))
    # A short bottom scrim so captions read, leaving the top two-thirds bright.
    scrim = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(scrim)
    for y in range(H):
        v = 0
        if y > H * 0.55:
            v = int(150 * ((y - H * 0.55) / (H * 0.45)) ** 1.2)
        d.line([(0, y), (W, y)], fill=v)
    im = Image.composite(Image.new("RGB", (W, H), (8, 12, 24)), im, scrim)
    im.save(out, quality=95)


_words = thai_text.words
wrap = thai_text.wrap


# Caption block: the hook is the hook line (big), the rest are story lines. The
# font is chosen per line so a short line fills the frame and a long one still fits
# in a punchy number of lines -- a single fixed size looked either tiny or cramped.
CAPTION_MAX_LINES = 4
# Pictures per clip: a scene should not hold one still for the whole read.
SCENE_ART = 8

# The Shorts player draws its own UI over the video: the like/comment/share rail on
# the right (~0.84W and in) and the channel bar at the bottom (~0.88H and down). A
# caption that runs under them is hidden. Measured 2026-11-12: with centred text the
# right edge reached 0.93W, so EVERY one of the 3551 captions in the pools ran under
# the button rail. Captions are now left-aligned inside this safe box instead.
SAFE_LEFT = 0.06          # fraction of W
SAFE_RIGHT = 0.84         # text must end before the right-side rail
SAFE_TOP = 0.10           # fraction of H
SAFE_BOTTOM = 0.88        # text must end before the bottom channel bar
STROKE = 6                # at 1080 wide; scaled by SCALE below so 4K reads the same
# The frame is 4K now (K, 2026-11-23) but the type must keep the proportions it had
# at 1080x1920, so every absolute size is multiplied by this.
SCALE = W / 1080


def caption_layout(text: str, big: bool) -> dict:
    """The font size, wrapped lines, and the safe box for one caption.

    Shared by caption_image() and the caption guard, so the guard measures the same
    geometry that gets drawn (the earlier duplication is exactly how the text came
    to sit over bright art and under the player UI, with nothing to catch it).
    """
    probe = Image.new("L", (W, H))
    d = ImageDraw.Draw(probe)
    left = int(SAFE_LEFT * W)
    max_w = int(SAFE_RIGHT * W) - left - 2 * int(STROKE * SCALE)
    hi, lo = ((120, 78) if big else (92, 62))
    hi, lo = int(hi * SCALE), int(lo * SCALE)
    size = hi
    f = font("Kanit-Bold.ttf", size)
    lines = wrap(d, text, f, max_w)
    widest = max((d.textlength(ln, font=f) for ln in lines), default=0)
    # Word breaks make a line wider than the character wrap did, so the box -- not just
    # the line count -- decides when to shrink. The caption guard caught the overflow.
    while size > lo and (len(lines) > CAPTION_MAX_LINES or widest > max_w):
        size -= 4
        f = font("Kanit-Bold.ttf", size)
        lines = wrap(d, text, f, max_w)
        widest = max((d.textlength(ln, font=f) for ln in lines), default=0)
    lh = int(size * 1.35)
    total = lh * len(lines)
    y = int(H * 0.66) if not big else int(H * 0.42)
    y = max(int(SAFE_TOP * H), min(y, int(SAFE_BOTTOM * H) - total))
    widest = max((d.textlength(ln, font=f) for ln in lines), default=0)
    return {"font": f, "size": size, "lines": lines, "lh": lh, "total": total,
            "y": y, "widest": widest, "x": left}


def caption_image(text: str, out: str, big: bool = False, panel: bool = True) -> None:
    lay = caption_layout(text, big)
    f, size, lines = lay["font"], lay["size"], lay["lines"]
    lh, total, y, widest, left = (lay["lh"], lay["total"], lay["y"],
                                  lay["widest"], lay["x"])

    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # A dark rounded panel behind the block guarantees the text reads whatever the
    # backdrop's brightness is. Measured 2026-11-12: the big hook sits at 0.42H but
    # the backdrop scrim only starts at 0.55H, so the hook landed on bright art
    # (mean luminance up to 195 of 255) where white-on-art is ~1.3:1 -- unreadable.
    # The panel is sized to the text, so the rest of the frame stays bright.
    pad_x, pad_y = int(size * 0.42), int(size * 0.30)
    if panel:
        d.rounded_rectangle(
            [left - pad_x, y - pad_y, left + widest + pad_x, y + total + pad_y],
            radius=int(size * 0.34), fill=(6, 10, 22, 172))
    # a gold accent bar marks the block's left edge, the channel's signature
    d.rectangle([left - pad_x, y + 4, left - pad_x + max(6, size // 12), y + total - 4],
                fill=GOLD)
    for i, ln in enumerate(lines):
        d.text((left, y + i * lh), ln, font=f, fill=GOLD if big else WHITE,
               stroke_width=int(STROKE * SCALE), stroke_fill=(0, 0, 0, 235))
    im.save(out)


def normalise(src: str, out: str, tp_ceiling: float | None = None) -> None:
    """Two-pass loudnorm to -14 LUFS with a hard true-peak ceiling.

    A single-pass loudnorm does not honour the true-peak target reliably: measured
    on the first GenX Short it landed at -1.3 dBTP, over the -3 dBFS the channel
    is required to keep. The two-pass form measures first, then applies the
    measured values, and alimiter is a final guarantee rather than a hope.

    loudnorm in linear mode can miss the integrated target when the mix carries a
    music bed (the bed eats the headroom). The finished wav is measured and, if it
    is off target, one closed-loop pass pins it -- so the output is at -14 LUFS by
    measurement, not by a fixed guess that drifts when the mix changes.

    `tp_ceiling` overrides TP_WAV for the AAC closed loop in `mux_guarded`.
    """
    ceiling = TP_WAV if tp_ceiling is None else tp_ceiling
    # acompressor first: a bare narrator read has ~18 dB of crest factor, so
    # loudnorm alone cannot reach -14 LUFS without the true peak breaking -3 dBFS.
    # Measured on the first GenX Short, this chain lands at -14.x LUFS / -3.0 dBTP.
    chain = (f"acompressor=threshold={COMP_TH}:ratio={COMP_RATIO}:attack=3:release=120,"
             f"loudnorm=I={LUFS}:TP={ceiling}:LRA=11")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", src,
                        "-af", chain + ":print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    tail = r.stderr[r.stderr.rfind("{"):]
    tail = tail[:tail.rfind("}") + 1]
    m = json.loads(tail)
    run(["ffmpeg", "-y", "-i", src, "-af",
         f"{chain}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
         f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
         f":offset={m['target_offset']}:linear=true,"
         f"alimiter=limit={ceiling}dB:level=disabled",
         "-ar", "48000", "-c:a", "pcm_s16le", out])
    # A bed can leave loudnorm short of the target (measured 2026-11-18: a bed mix
    # landed -15.4 LUFS). Correct with a MEASURED closed loop, not a raw volume
    # gain: loudnorm trades loudness against the true peak, so it reaches -14 while
    # keeping -3 dBTP, whereas volume+alimiter pushed the true peak to -2.4 (over
    # the ceiling). Skipped when already on target, so a correct build is untouched.
    #
    # Measured 2026-11-19: a 2.6 s clip sat at -16.1 LUFS with the true peak already
    # at -3.0, so loudnorm had no headroom and every loudnorm-only retry plateaued at
    # -17..-18. A short clip has a high crest factor, so reaching -14 means taking
    # the peaks down: gain up, limit at the ceiling, measure, repeat. The loop reads
    # the target from LUFS/TP -- the gain is derived from measurement, never fixed.
    #
    # The limiter is sample-peak, so the TRUE peak lands above it (measured -2.4 with
    # a -3.0 limit). The ceiling therefore drives the limiter too: each pass lowers
    # it by the overshoot it measured, instead of assuming a fixed margin.
    #
    # The loop aims at TP_WAV, not the house TP: the upload gate holds at -2.5 dBTP
    # and the AAC mux adds up to +0.30 dB, so a WAV sitting at -3.0 could still be
    # held (measured 1/10 test runs, 2026-11-20). Aiming lower is the fix Gemini
    # chose; loosening the gate was rejected.
    limit = ceiling
    for _ in range(10):
        lufs, peak = measure_loudness(out)
        if lufs is None:
            break
        loud_ok = abs(lufs - LUFS) <= 0.3
        peak_ok = peak is None or peak <= ceiling
        if loud_ok and peak_ok:
            break
        gain = 0.0 if loud_ok else min(LUFS - lufs, 12.0)
        if peak is not None and peak > ceiling:
            # alimiter limits the SAMPLE peak, so the true peak plateaus above the
            # limit (measured 2026-11-20: limits -3.0/-3.3/-3.6 all left the true
            # peak at -2.8; -4.0 moved it to -3.1). Stepping down one-for-one needs
            # several passes to clear that plateau, so the loop gets enough of them.
            limit -= max(0.15, peak - ceiling)
        tmp = out + ".pin.wav"
        run(["ffmpeg", "-y", "-i", out, "-af",
             f"volume={gain:.2f}dB,alimiter=limit={limit:.2f}dB:attack=2:release=60:"
             f"level=disabled",
             "-ar", "48000", "-c:a", "pcm_s16le", tmp])
        os.replace(tmp, out)


def mux_guarded(silent: str, mixed: str, out: str, work: str,
                tp_ceiling: float | None = None) -> str:
    """Normalise, mux, and re-normalise until the MUXED file clears the gate.

    The WAV ceiling cannot guarantee the muxed true peak: AAC adds an overshoot
    that depends on the signal. Measured 2026-12-13, a bed mix that met TP_WAV
    muxed to -1.7 dBTP and the gate refused it -- one run in ~20 on a hostile
    synthetic bed. A fixed margin either wastes headroom or still loses, so the
    ceiling is lowered by the overshoot the finished file actually measures.
    """
    norm = os.path.join(work, "norm.wav")
    target = TP_WAV if tp_ceiling is None else tp_ceiling
    gate = GATE_TP_CEIL - 0.1
    tp = None
    for _ in range(4):
        normalise(mixed, norm, tp_ceiling=target)
        run(["ffmpeg", "-y", "-i", silent, "-i", norm, "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out])
        _, tp = measure_loudness(out)
        if tp is None or tp <= gate:
            return out
        target -= max(0.25, tp - gate + 0.1)
    raise RuntimeError(
        f"muxed true peak {tp:.2f} dBTP is still above the gate ceiling {gate:.2f} "
        "after 4 passes; refusing to hand a held file to the uploader")


def spoken_sequence(script: dict, cta_mid: bool = False) -> list[str]:
    """The caption/voice order: hook, story lines, and the CTA.

    Default keeps the CTA last. `cta_mid` drops it in after the story's peak
    (CTA_MID_RATIO through the lines) -- the ch4 experiment. Kept separate from
    build() so the placement is unit-tested without running ffmpeg.
    """
    seq = [script["hook"], *script["lines"]]
    if cta_mid:
        pos = 1 + round(len(script["lines"]) * CTA_MID_RATIO)
        seq.insert(min(pos, len(seq)), script["cta"])
    else:
        seq.append(script["cta"])
    # Several vetted scripts already end their `lines` with the CTA sentence, so
    # appending it read the same sentence twice at the tail (the reviewer heard
    # it on clip 114, 2026-12-05). Keep the first occurrence of each sentence --
    # cta_mid makes the two copies non-adjacent, so an adjacent check is not enough.
    out: list[str] = []
    seen: set[str] = set()
    for line in seq:
        norm = " ".join(line.split())
        if norm in seen:
            continue
        seen.add(norm)
        out.append(line)
    return out


def _sharpest(paths: list[str]) -> str:
    """The cover comes from the sharpest opening shot, not the first one.

    Measured 2026-12-05: the first dharma hit was a bokeh light, so the cover was
    a blur with a title on it. A cover is the one frame that decides the tap.
    """
    import numpy as np
    best, best_v = "", -1.0
    for p in paths:
        tmp = p + ".cover.jpg"
        try:
            run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", p,
                 "-frames:v", "1", tmp])
            g = np.asarray(Image.open(tmp).convert("L"), dtype=np.float32)
            v = float((np.abs(np.diff(g, axis=0)[:, :-1])
                       + np.abs(np.diff(g, axis=1)[:-1, :])).var())
        except Exception:  # noqa: BLE001 - an unreadable shot just loses the vote
            v = 0.0
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        if v > best_v:
            best, best_v = p, v
    return best or (paths[0] if paths else "")


def build(script: dict, out_dir: str, art: str | None, music: str | None,
          cta_mid: bool = False, voice: str | None = None, rate: str | None = None,
          arts: list[str] | None = None, reel: bool = False,
          reel_theme: str | None = None,
          reel_ledger: str | None = None) -> str:
    sid = script["id"]
    d = os.path.join(out_dir, sid)
    os.makedirs(d, exist_ok=True)

    # Spoken text: hook, then the lines, then the CTA. Blank lines become the
    # pause edge-tts reads between them, so the read breathes.
    #
    # cta_mid moves the CTA to just after the story's peak (K's ch4 experiment,
    # 2026-11-09). Measured: ch4 watched to the end (59.5% avg) but converted
    # 1.79 subs/1k vs ch1's 5.38 and 0 shares/comments -- a subscribe ask at the
    # tail lands after the viewer has swiped. A five-advisor panel put the CTA
    # mid-clip; this is that change, kept to the channel the numbers flag.
    seq = spoken_sequence(script, cta_mid)
    spoken = "\n".join(seq)
    voice_mp3 = os.path.join(d, "voice.mp3")
    if not os.path.exists(voice_mp3):
        # K's cloned voice when it is configured (see tts_fish.py), the house
        # edge-tts voice otherwise. Either way the file lands at voice.mp3, so a
        # voice already synthesised by hand is never overwritten.
        try:
            import tts_fish
        except ImportError:
            tts_fish = None
        if tts_fish and tts_fish.available():
            tts_fish.synth(spoken, voice_mp3)
        else:
            asyncio.run(speak(spoken, voice_mp3, voice or VOICE, rate or RATE))
    dur = duration(voice_mp3)

    # Captions: one PNG per line, shown for its share of the audio. The order
    # must match `seq` so a mid-clip CTA shows where it is spoken.
    shown = seq
    cards = []
    for i, text in enumerate(shown):
        p = os.path.join(d, f"cap_{i:02d}.png")
        caption_image(text, p, big=(i == 0))
        cards.append(p)

    # Rough per-line timing: proportional to character count. Exact timing is
    # not needed for a Short; the card changes feel deliberate either way.
    weights = [max(1, len(t)) for t in shown]
    tot = sum(weights)
    bounds, acc = [], 0.0
    for wgt in weights:
        acc += dur * wgt / tot
        bounds.append(acc)

    # Real footage (K, 2026-12-05: "the picture is the same cover every time,
    # Shorts too"). One licence-clean b-roll shot per spoken line, graded by the
    # one approved chain and recorded in a ledger so no two clips share a shot.
    # If Coverr cannot supply one, fall back to the still path below rather than
    # failing the build.
    parts = []
    shots: list[str] = []
    prev = 0.0
    if reel:
        try:
            import make_reel as MR
            queries = MR.THEMES.get(reel_theme or "genx", MR.THEMES["genx"])
            led = MR.load_ledger(reel_ledger)
            avoid, titles = set(led["used"]), set()
            for i, (text, end) in enumerate(zip(shown, bounds)):
                seg_len = max(0.4, end - prev)
                prev = end
                got = MR.pick_shot(queries, avoid, d, i, titles)
                if not got:
                    raise RuntimeError("no unused shot")
                clip, hit = got
                shots.append(clip)
                name = str(hit.get("base_filename") or hit.get("id"))
                avoid.add(str(hit.get("id")))
                titles.add(str(hit.get("title", "")).strip().lower())
                led["used"][name] = sid
                cap = os.path.join(d, f"reelcap_{i:02d}.png")
                MR.caption_png(text, cap, 1080, 1920, vertical=True)
                seg = os.path.join(d, f"seg_{i:02d}.mp4")
                MR.scene(clip, cap, seg_len, 1080, 1920, seg)
                parts.append(seg)
            MR.save_ledger(reel_ledger, led)
            print(f"  reel: {len(parts)} real shots")
        except Exception as exc:  # noqa: BLE001 - a dead source must not stop the clip
            print(f"  reel unavailable ({exc}); falling back to stills")
            parts = []
            prev = 0.0

    # One picture per scene, not one for the whole clip. The owner's note
    # (2026-12-05) was that every Short showed the same image the whole way
    # through; a still that never changes is a slideshow, not a video.
    pool = [a for a in (arts or []) if a and os.path.exists(a)] or ([art] if art else [])
    if not parts:
        for i in range(len(cards)):
            bgp = os.path.join(d, f"bg_{i:02d}.jpg")
            backdrop(bgp, pool[i % len(pool)] if pool else None)

    # Assemble: loop the still, overlay each caption for its window, mux audio.
    for i, (card, end) in enumerate(zip(cards, bounds)):
        if parts and i < len(parts):
            prev = end
            continue
        bg = os.path.join(d, f"bg_{i:02d}.jpg")
        seg = os.path.join(d, f"seg_{i:02d}.mp4")
        seg_len = max(0.4, end - prev)
        # Limited range (tv) + bt709 to match the long-form standard. Without the
        # explicit range the source JPEGs decode as full-range (pc) and the encode
        # inherits yuvj420p, which plays washed-out or crushed on most players
        # (docs/RECIPE.md; measured 2026-11-17 on a built Short: yuvj420p/pc/bt470bg).
        # A still picture is not a video: measured 2026-12-05, both channels were held
        # because the background was a looped JPEG and the reviewer saw "a still card"
        # (median frame change 0.0). A slow zoom keeps the frame alive without moving
        # the text, which is the look the reference clips have.
        frames = max(1, int(round(seg_len * 30)))
        # A slow push is not enough: the reviewer (eyes, 2026-12-05) still called
        # the background a still picture. Each scene now also pans across the
        # picture, alternating direction, so movement is visible frame to frame.
        drift = f"(iw-iw/zoom)*on/{frames}" if i % 2 == 0 else f"(iw-iw/zoom)*(1-on/{frames})"
        vf = (f"[0:v]scale={W}:{H}:flags=lanczos,"
              f"zoompan=z='min(1+0.12*on/{frames},1.20)':x='{drift}':"
              f"y='(ih-ih/zoom)*0.5':d=1:s={W}x{H}:fps=30[bg];"
              f"[1:v]scale={W}:{H}[c];[bg][c]overlay=0:0,"
              f"format=yuv420p,setparams=range=tv:colorspace=bt709:"
              f"color_primaries=bt709:color_trc=bt709[v]")
        cmd = ["ffmpeg", "-y", "-loop", "1", "-t", f"{seg_len:.3f}", "-i", bg,
               "-loop", "1", "-t", f"{seg_len:.3f}", "-i", card,
               "-filter_complex", vf, "-map", "[v]",
               "-r", "30", "-pix_fmt", "yuv420p",
               "-color_range", "tv", "-colorspace", "bt709",
               "-color_primaries", "bt709", "-color_trc", "bt709",
               "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "20", seg]
        run(cmd)
        parts.append(seg)
        prev = end

    listfile = os.path.join(d, "parts.txt")
    with open(listfile, "w") as fh:
        for p in parts:
            # ffmpeg resolves relative paths in a concat list against the list
            # file's own directory, so a relative path here is doubled. Absolute
            # paths are unambiguous.
            fh.write(f"file '{os.path.abspath(p)}'\n")
    silent = os.path.join(d, "silent.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile,
         "-c", "copy", silent])
    if reel and parts and len(parts) == len(cards):
        import make_reel as MR
        up = os.path.join(d, "silent_4k.mp4")
        MR.upscale(silent, up, 2160, 3840)
        silent = up

    out = os.path.join(d, f"short_{sid}.mp4")
    # Mix the voice (and optional bed) to a normalised wav, then mux it under the
    # already-encoded video. Doing loudness in one pass over the mux is what let
    # the true peak run to -1.3 dBTP.
    mixed = os.path.join(d, "mix.wav")
    if music and os.path.exists(music):
        # -stream_loop repeats the bed if it is shorter than the read, so a short
        # CC0 bed still covers the whole clip instead of dropping out mid-sentence.
        # normalize=0 keeps the voice at its own level; the default amix halves
        # every input, which dropped the mix ~0.6 LU below the music-less cut.
        v_lufs = measure_audio(voice_mp3) or -20.0
        vol = bed_gain(music, v_lufs)
        print(f"  bed gain {vol:.3f} ({20 * math.log10(vol):.1f} dB)")
        run(["ffmpeg", "-y", "-i", voice_mp3, "-stream_loop", "-1", "-i", music,
             "-filter_complex",
             f"[1:a]volume={vol:.4f}[m];[0:a][m]amix=inputs=2:duration=first:"
             "dropout_transition=0:normalize=0[a]",
             "-map", "[a]", "-ar", "48000", mixed])
    else:
        run(["ffmpeg", "-y", "-i", voice_mp3, "-ar", "48000", mixed])
    mux_guarded(silent, mixed, out, d)
    print(f"  {sid}: {duration(out):.1f}s -> {out}")

    # A Short is not publishable without a 9:16 thumbnail, so the build makes one
    # and then holds itself to `short_standard`. A build that cannot meet the
    # standard FAILS here instead of handing a substandard file to the uploader.
    thumb = os.path.join(d, f"short_{sid}.jpg")
    # A cover cut from the finished clip carries the caption plate baked in (text
    # over text). With real footage the first shot is the cover's own picture;
    # with generated art the art file is already clean, so the hook is drawn once.
    if parts and shots:
        thumb_src = ["--video", _sharpest(shots[:3])]
    elif art and os.path.exists(art):
        thumb_src = ["--art", art]
    else:
        thumb_src = ["--video", out]
    run([sys.executable, os.path.join(HERE, "make_short_thumbnail.py"),
         *thumb_src, "--hook", script.get("hook", ""), "--out", thumb])
    ok, reasons, metrics = std.verify_short(out, thumb)
    if not ok:
        raise RuntimeError(f"{sid} does not meet short_standard: {reasons}")
    print(f"  {sid}: standard PASS ({metrics.get('size')}, {metrics.get('lufs')} LUFS, "
          f"TP {metrics.get('true_peak')} dBFS, {metrics.get('duration_sec')}s) -> {thumb}")
    return out


def pick_art(art_dir: str, sid: str) -> str | None:
    """Choose one still from a folder, stable across rebuilds.

    Kept for the remake rail and as a last resort. It is NOT how a new Short gets
    its picture: a folder of ten stills shared by a hundred clips repeats every
    image about ten times, which the owner forbade ("no two clips may share an
    image, ever"). unique_art() generates one image per clip instead.
    """
    if not art_dir or not os.path.isdir(art_dir):
        return None
    pool = sorted(f for f in os.listdir(art_dir)
                  if f.lower().endswith((".jpg", ".jpeg", ".png")))
    if not pool:
        return None
    h = 0
    for ch in sid:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return os.path.join(art_dir, pool[h % len(pool)])


@contextlib.contextmanager
def ledger_lock(ledger_path: str | None):
    """Hold an exclusive lock on a ledger file for a read-pick-write.

    One implementation for every claim path (this module and parallel_pipeline).
    Measured 2026-11-19: two clip builders sharing a ledger without this picked
    the same free picture and both wrote themselves down, so two clips shipped
    one image. The lock file is separate from the ledger (`<ledger>.lock`) so the
    ledger itself stays a plain JSON file a human can read.
    """
    if not ledger_path:
        yield
        return
    lock_path = ledger_path + ".lock"
    os.makedirs(os.path.dirname(os.path.abspath(lock_path)), exist_ok=True)
    fh = open(lock_path, "w")
    try:
        _lock(fh)
        yield
    finally:
        try:
            _unlock(fh)
        finally:
            fh.close()


def _lock(fh) -> None:
    try:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    except ImportError:
        import msvcrt
        fh.seek(0)
        while True:
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                return
            except OSError:
                time.sleep(0.05)


def _unlock(fh) -> None:
    try:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except ImportError:
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


def _library_index(url: str, ttl: float = 600.0) -> list[str]:
    """Filenames in the PC1 art library, cached locally for `ttl` seconds.

    A 5,000-piece index is a few hundred KB; refetching it per clip would be slow
    and rude to the link, so it is cached under work/. The cache is keyed on the
    URL: measured 2026-11-19, a single shared cache file let a test server's
    8-piece index answer for the real library and every clip fell back.
    """
    tag = hashlib.sha256(url.rstrip("/").encode("utf-8")).hexdigest()[:12]
    cache = os.path.join(ROOT, "work", f".art_library_index_{tag}.json")
    try:
        if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < ttl:
            with open(cache, encoding="utf-8") as fh:
                return json.load(fh).get("files", [])
    except (OSError, ValueError):
        pass
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/index.json", timeout=60) as fh:
            data = json.loads(fh.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 - an unreachable PC1 must fall back, not crash
        return []
    files = sorted(i["file"] for i in data.get("items", [])
                   if str(i.get("file", "")).lower().endswith(".png"))
    try:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        tmp = cache + ".part"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"files": files}, fh)
        os.replace(tmp, cache)
    except OSError:
        pass
    return files


def library_art(d: str, sid: str, library_url: str, ledger_path: str | None) -> str | None:
    """Claim one picture from the PC1 art library that no other clip uses.

    Same rule as unique_art(): one clip, one image, never shared. The library is
    a fixed set, so the identity check is the file name (each piece is rendered
    from its own generator/seed) and the md5 is recorded in the committed ledger
    exactly as before. Returns None when the library cannot be read, so the
    caller falls back to generating.

    The read-pick-write is done under an exclusive lock on the ledger. Measured
    2026-11-19 (Gemini review of this path): without it, two clip builders running
    at once both read the same ledger, both pick the same free piece, and both
    write themselves down -- the exact "two clips share one image" the owner
    forbade. The lock is what makes the ledger a claim rather than a note.
    """
    cache = os.path.join(d, "art.jpg")
    if os.path.exists(cache):
        return cache
    files = _library_index(library_url)
    if not files:
        return None
    with ledger_lock(ledger_path):
        used: dict[str, str] = {}
        if ledger_path and os.path.exists(ledger_path):
            try:
                with open(ledger_path, encoding="utf-8") as fh:
                    used = json.load(fh).get("md5", {})
            except (OSError, ValueError):
                used = {}
        taken = {v for v in used.values()}
        start = int(hashlib.sha256(sid.encode("utf-8")).hexdigest()[:8], 16) % len(files)
        for bump in range(min(len(files), 64)):
            name = files[(start + bump) % len(files)]
            if name in taken:
                continue
            try:
                with urllib.request.urlopen(
                        library_url.rstrip("/") + "/" + name, timeout=120) as fh:
                    data = fh.read()
            except Exception:  # noqa: BLE001 - try the next piece
                continue
            md5 = hashlib.md5(data).hexdigest()
            if used.get(md5, sid) != sid:
                continue
            os.makedirs(d, exist_ok=True)
            with open(cache, "wb") as fh:
                fh.write(data)
            if ledger_path:
                used[md5] = sid
                tmp = f"{ledger_path}.{os.getpid()}.part"
                os.makedirs(os.path.dirname(ledger_path), exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump({"md5": used}, fh, ensure_ascii=False, indent=2)
                os.replace(tmp, ledger_path)
            print(f"  art {sid}: library {name} md5 {md5[:8]}")
            return cache
    return None


def unique_art(d: str, sid: str, hook: str, art_style: str | None,
               art_dir: str | None, ledger_path: str | None,
               library_url: str | None = None, variant: int = 0) -> str | None:
    """One image that no other clip uses. Measured 2026-11-09: pick_art over a
    10-still pool gave each ch4 image to ~5 of its 49 live Shorts, ch2 to ~11 of
    104. The owner forbade repeats, so a new Short now gets a picture generated
    from a seed of its own id, and the md5 of every image made is kept in a
    committed ledger -- if a generation ever collides, it is re-seeded.

    variant > 0 makes the second, third... picture of the same clip, each seeded
    from the id plus the variant, so one Short can change its picture scene by
    scene instead of holding one still for forty seconds.

    Cached at <d>/art.jpg so a rebuild of the same clip reuses the exact picture
    the reviewer already saw (the render dir is stable for one id)."""
    cache = os.path.join(d, "art.jpg" if variant == 0 else f"art_{variant}.jpg")
    if os.path.exists(cache):
        return cache
    if library_url and variant == 0:
        # The PC1 library is the preferred source: pieces are rendered ahead of
        # time at 2K, so a clip costs no generation call. An empty/unreachable
        # library returns None and the code below generates one as before.
        got = library_art(d, sid, library_url, ledger_path)
        if got:
            return got
    if not art_style:
        return pick_art(art_dir, sid) if variant == 0 else None
    import gen_cover_image as G
    seed0 = int(hashlib.sha256(sid.encode("utf-8")).hexdigest()[:8], 16) + variant
    used, used_ph = {}, {}
    if ledger_path and os.path.exists(ledger_path):
        try:
            with open(ledger_path, encoding="utf-8") as fh:
                ledger = json.load(fh)
            used = ledger.get("md5", {})
            used_ph = ledger.get("phash", {})
        except (OSError, ValueError):
            used, used_ph = {}, {}
    # The first three attempts vary the seed inside the prompt's scene; after
    # that, force the next archetype. A prompt like "เทียน" would otherwise
    # keep drawing candles and the no-repeat rule would have no way out.
    # Each variant starts on a different archetype, so one clip does not end up
    # with eight pictures of the same place.
    base_scene = G.pick_scene(hook or "", seed0)
    scenes = list(G.SCENES)
    if variant:
        base_scene = scenes[(scenes.index(base_scene) + variant) % len(scenes)]
    for bump in range(12):
        scene = None
        if variant or bump >= 3:
            step = bump - 2 if bump >= 3 else 0
            scene = scenes[(scenes.index(base_scene) + step) % len(scenes)]
        data, source = G.generate(art_style, hook or "", seed0 + bump, W, H,
                                  procedural=bump > 0, scene=scene)
        if not data:
            continue
        md5 = hashlib.md5(data).hexdigest()
        ph = upload_gate.phash_bytes(data)
        owner = f"{sid}#{variant}"
        close = any(str(other_owner) != owner
                    and upload_gate.hamming(ph, other) <= upload_gate.PHASH_NEAR
                    for other, other_owner in used_ph.items())
        if used.get(md5, sid) == sid and not close:
            os.makedirs(d, exist_ok=True)
            with open(cache, "wb") as fh:
                fh.write(data)
            if ledger_path:
                used[md5] = sid
                used_ph[ph] = owner
                tmp = ledger_path + ".part"
                os.makedirs(os.path.dirname(ledger_path), exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump({"md5": used, "phash": used_ph}, fh,
                              ensure_ascii=False, indent=2)
                os.replace(tmp, ledger_path)
            print(f"  art {sid}: {source} scene {scene or base_scene} "
                  f"seed {seed0 + bump} md5 {md5[:8]} ph {ph[:8]}")
            return cache
    return pick_art(art_dir, sid) if variant == 0 else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scripts", default=os.path.join(ROOT, "content", "ch2_shorts", "scripts.json"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "work", "ch2_shorts"))
    ap.add_argument("--art", help="background image (default: a dark gradient)")
    ap.add_argument("--art-dir", help="directory of stills; one is picked per short")
    ap.add_argument("--art-style", help="generate a unique image per short with this "
                    "gen_cover_image style (dharma|family); preferred over --art-dir")
    ap.add_argument("--art-ledger", help="JSON file recording every generated image's "
                    "md5, so a clip can never reuse another clip's picture")
    ap.add_argument("--art-library", help="URL of the PC1 art library (e.g. "
                    "https://host/art). When set it is preferred over generating: one "
                    "unused piece is pulled and recorded in --art-ledger")
    ap.add_argument("--music", help="optional bed to mix under the voice")
    ap.add_argument("--cta-mid", action="store_true",
                    help="speak the CTA after the story's peak instead of at the tail "
                         "(ch4 experiment: a tail CTA lands after the viewer swiped)")
    ap.add_argument("--voice", default=None,
                    help=f"edge-tts voice (default {VOICE})")
    ap.add_argument("--rate", default=None,
                    help=f"edge-tts pace (default {RATE})")
    ap.add_argument("--probe", action="store_true",
                    help=f"build the changed clip a withheld channel comes back with: "
                         f"read at {RATE_ALT} instead of {RATE}, so the recovery is audible")
    ap.add_argument("--index", action="append", help="build only these ids")
    ap.add_argument("--reel", action="store_true",
                    help="build the picture from real b-roll (one shot per line) "
                         "instead of generated stills; falls back if the source is down")
    ap.add_argument("--reel-theme", default=None, help="shot theme (dharma|genx|kongkeat)")
    ap.add_argument("--reel-ledger", default=None,
                    help="JSON of shots already used, so no two clips share one")
    args = ap.parse_args()
    if args.probe and not args.rate:
        args.rate = RATE_ALT

    with open(args.scripts, encoding="utf-8") as fh:
        scripts = json.load(fh)
    if args.index:
        scripts = [s for s in scripts if s["id"] in args.index]
    os.makedirs(args.out_dir, exist_ok=True)
    failures: list[str] = []
    for s in scripts:
        if args.art:
            art = args.art
        elif args.art_style:
            art = unique_art(os.path.join(args.out_dir, s["id"]), s["id"], s.get("hook", ""),
                             args.art_style, args.art_dir, args.art_ledger,
                             args.art_library)
            # one picture per spoken line: four pictures across nine scenes showed
            # the same image twice, which is the repeat the owner objected to
            want = min(SCENE_ART, max(1, len(spoken_sequence(s, args.cta_mid))))
            arts = [art] + [unique_art(os.path.join(args.out_dir, s["id"]), s["id"],
                                       s.get("hook", ""), args.art_style, args.art_dir,
                                       args.art_ledger, None, variant=v)
                            for v in range(1, want)]
            arts = [a for a in arts if a]
        else:
            art = pick_art(args.art_dir, s["id"])
            arts = [art] if art else []
        try:
            build(s, args.out_dir, art, args.music, cta_mid=args.cta_mid,
                  voice=args.voice, rate=args.rate, arts=arts, reel=args.reel,
                  reel_theme=args.reel_theme, reel_ledger=args.reel_ledger)
        except RuntimeError as exc:
            failures.append(f"{s['id']}: {exc}")
    if failures:
        print("FAILED (not a partial pass):\n  " + "\n  ".join(failures))
        return 1
    print(f"built {len(scripts)} short(s) in {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
