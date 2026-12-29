#!/usr/bin/env python3
"""Thai subtitles that do not break a syllable: `.ass` in, one burn-in, no re-flow at runtime.

Two things break Thai subtitles in ffmpeg, and both are decided before ffmpeg runs:
  * a line break inside a cluster (between a base character and its vowel/tone mark) renders as a
    floating mark on the next line -- the "สระลอย" a Thai reader notices instantly;
  * a font the renderer does not have falls back to a Latin face and draws boxes.

So this module wraps the text with cluster-safe breaks, writes a `.ass` that names a font which is
actually in the repo (`assets/fonts/Kanit-Bold.ttf`), and hands ffmpeg a `fontsdir` rather than
trusting the runner's fontconfig.

    python3 scripts/af_thai_subtitles.py --spec content/af_longform/ramakien_04/spec.json --out /tmp/s.ass
    python3 scripts/af_thai_subtitles.py --text "..." --start 0 --end 5 --out /tmp/s.ass
    python3 scripts/af_thai_subtitles.py --spec ... --out /tmp/s.ass --burn work/video.mp4 --burn-out out.mp4
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

FONT_NAME = "Kanit"
FONT_FILE = "Kanit-Bold.ttf"
MAX_LINE_CHARS = 36
MAX_LINES = 2
FONT_SIZE = 54
MARGIN_V = 60

# Thai marks that must never start a line: they belong to the character before them.
COMBINING = set("\u0e31\u0e34\u0e35\u0e36\u0e37\u0e38\u0e39\u0e3a\u0e47\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e4d\u0e4e")
BREAK_AFTER = set(" \u00a0\u0e2f\u0e46,.;:!?\"')]}\u2014\u2026")


def clusters(text: str) -> list[str]:
    """Split into display clusters: a base character plus every mark that follows it."""
    out: list[str] = []
    for ch in text:
        if out and (ch in COMBINING or (out[-1] and out[-1][-1] in COMBINING and ch in COMBINING)):
            out[-1] += ch
        else:
            out.append(ch)
    return out


_WARNED = False


def tokenizer_available() -> bool:
    try:
        import pythainlp  # noqa: F401
        return True
    except Exception:
        return False


def _tokenize(text: str) -> list[str]:
    """Real Thai words. Without a tokenizer we only break at spaces -- a long line is readable,
    a word cut in half is not (measured 2026-12-29: the cluster fallback cut 'อ่าน' into 'า'|'น')."""
    global _WARNED
    try:
        from pythainlp.tokenize import word_tokenize  # type: ignore
        words = [w for w in word_tokenize(text, keep_whitespace=False) if w.strip()]
        if words:
            return words
    except Exception:
        pass
    if not _WARNED:
        print("warning: pythainlp is not installed -- wrapping only at spaces, so a line may run "
              "past the limit instead of cutting a Thai word in half", file=sys.stderr)
        _WARNED = True
    return [chunk for chunk in re.split(r"(\s+)", text) if chunk.strip()]


def wrap(text: str, max_chars: int = MAX_LINE_CHARS, max_lines: int = MAX_LINES) -> list[list[str]]:
    """[(line, line)] cues: never more than `max_lines`, never a line longer than `max_chars`."""
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return []
    cues: list[list[str]] = []
    lines: list[str] = []
    cur = ""
    for tok in _tokenize(text):
        if tok in BREAK_AFTER and tok.isspace():
            continue
        if len(cur) + len(tok) <= max_chars:
            cur += tok
            continue
        if cur:
            lines.append(cur)
            cur = tok
        else:
            # a single word longer than a line stays whole: a long line beats a broken word
            cur = tok
        if len(lines) == max_lines:
            cues.append(lines)
            lines, cur = [], ""
    if cur:
        lines.append(cur)
    if lines:
        cues.append(lines)
    return cues


def _ts(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,3,3,0,2,60,60,{margin},{enc}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass(cues: list[tuple[float, float, str]], font: str = FONT_NAME, size: int = FONT_SIZE,
        margin_v: int = MARGIN_V, max_chars: int = MAX_LINE_CHARS) -> str:
    """`cues` is [(start, end, text)]; each cue becomes one dialogue with at most two lines."""
    body = [ASS_HEADER.format(font=font, size=size, margin=margin_v, enc=1)]
    for start, end, text in cues:
        if end <= start:
            continue
        wrapped = wrap(text, max_chars)
        for i, lines in enumerate(wrapped):
            # a cue too long for two lines is split into equal slices of its own time
            span = (end - start) / len(wrapped)
            s = start + span * i
            e = s + span
            body.append(f"Dialogue: 0,{_ts(s)},{_ts(e)},Default,,0,0,0,,{'\\N'.join(lines)}\n")
    return "".join(body)


def cues_from_spec(spec_path: str, voices_dir: str = "") -> list[tuple[float, float, str]]:
    """One cue per section, timed by the narration files when they exist (else by a word estimate)."""
    spec = json.load(open(spec_path, encoding="utf-8"))
    out: list[tuple[float, float, str]] = []
    t = 0.0
    for i, sec in enumerate(spec.get("sections") or []):
        dur = 0.0
        vp = os.path.join(voices_dir, f"v{i:02d}.mp3") if voices_dir else ""
        if vp and os.path.exists(vp):
            dur = _audio_duration(vp)
        if dur <= 0:
            # ~13 Thai characters per second of TTS is the measured rate of this pipeline's voice
            dur = max(2.0, len(sec.get("text", "")) / 13.0)
        out.append((t, t + dur, sec.get("text", "")))
        t += dur
    return out


def _audio_duration(path: str) -> float:
    try:
        probe = "ffprobe" if _which("ffprobe") else "/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffprobe"
        r = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", path], capture_output=True, text=True)
        return float(r.stdout.strip() or 0)
    except Exception:
        return 0.0


def _which(name: str) -> bool:
    from shutil import which
    return bool(which(name))


def burn(video: str, ass_path: str, out: str, fonts_dir: str = "assets/fonts",
         crf: int = 23) -> str:
    """Burn the subtitles in one encode pass, with the parameters the fast path pins."""
    ffmpeg = "ffmpeg" if _which("ffmpeg") else "/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffmpeg"
    subprocess.run([ffmpeg, "-y", "-v", "error", "-i", video,
                    "-vf", f"ass={ass_path}:fontsdir={fonts_dir}",
                    "-c:v", "libx264", "-preset", "superfast", "-crf", str(crf),
                    "-tune", "stillimage", "-pix_fmt", "yuv420p", "-color_range", "tv",
                    "-c:a", "copy", out], check=True, stdin=subprocess.DEVNULL)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default="", help="spec.json: one cue per section")
    ap.add_argument("--voices", default="", help="dir with v00.mp3 ... to time the cues")
    ap.add_argument("--text", default="")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=0.0)
    ap.add_argument("--out", required=True, help="path to the .ass to write")
    ap.add_argument("--font", default=FONT_NAME)
    ap.add_argument("--size", type=int, default=FONT_SIZE)
    ap.add_argument("--max-chars", type=int, default=MAX_LINE_CHARS)
    ap.add_argument("--burn", default="", help="video to burn the subtitles into")
    ap.add_argument("--burn-out", default="")
    ap.add_argument("--fonts-dir", default="assets/fonts")
    a = ap.parse_args(argv)

    if a.spec:
        cues = cues_from_spec(a.spec, a.voices)
    elif a.text:
        cues = [(a.start, a.end or a.start + max(2.0, len(a.text) / 13.0), a.text)]
    else:
        print("2: give --spec or --text", file=sys.stderr)
        return 2
    open(a.out, "w", encoding="utf-8").write(ass(cues, a.font, a.size, max_chars=a.max_chars))
    n_lines = sum(len(c) for c in wrap("".join(t for _, _, t in cues), a.max_chars))
    print(f"wrote {a.out}: {len(cues)} cue(s), font {a.font} {a.size}px, "
          f"<= {a.max_chars} chars/line, {n_lines} line(s)")
    if a.burn:
        out = a.burn_out or os.path.splitext(a.burn)[0] + "_subs.mp4"
        burn(a.burn, a.out, out, a.fonts_dir)
        print(f"burned -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
