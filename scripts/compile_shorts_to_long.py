"""Compile published Shorts into one long-form video (the loop K asked for, 2026-12-28).

K's rule: a Short a day, posted daily; when enough Shorts have piled up, cut them into one
long-form compilation and post that; then start again. The one hard constraint is
**no repeated picture** (ห้ามภาพซ้ำ).

So this script refuses more often than it builds. It refuses when
  * fewer than `--min-shorts` distinct Shorts are available,
  * the same video id would appear twice,
  * two segment files are byte-identical (md5),
  * two segments open on the same picture (16x16 dHash, Hamming <= --max-phash-distance),
  * a Short was already used by an earlier compilation (ledger `content/<ch>_compilations.json`).

A compilation is a re-edit, not a concatenation: a made intro card, a 0.7 s crossfade between
segments, one music bed under the whole thing, and a single -14 LUFS master.

Usage:
    python3 scripts/compile_shorts_to_long.py --channel genx --shorts-dir work/ch1_shorts \
        --out work/long/genx_compile.mp4 --title "รวม 7 เรื่องที่ทำให้ใจเบาลง"
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

CHANNELS = {"genx": ("ch1", "content/ch1_shorts.json"),
            "dharma": ("ch2", "content/ch2_shorts.json"),
            "pcsev": ("ch4", "content/ch4_shorts.json")}
XFADE = 0.7
INTRO_S = 2.5
BED_UNDER_VOICE_DB = 16.0


def _add_static_ffmpeg() -> None:
    """Put the wheel's binaries on PATH from a sys.path that cannot shadow it.

    Same trap af_short_build.py already documents: `scripts/progress.py` is imported as
    `progress`, so static_ffmpeg's `from progress.bar import Bar` dies while `scripts/`
    is first on sys.path.
    """
    saved = list(sys.path)
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [x for x in sys.path
                   if x not in ("", here) and os.path.abspath(x) != here]
    try:
        import static_ffmpeg
        static_ffmpeg.add_paths()
    except Exception:  # noqa: BLE001 - a system ffmpeg on PATH is enough
        pass
    finally:
        sys.path[:] = saved


def _bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    _add_static_ffmpeg()
    return shutil.which(name) or name


FFMPEG, FFPROBE = _bin("ffmpeg"), _bin("ffprobe")


def probe_duration(path: str) -> float:
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise SystemExit(f"BLIND: ffprobe cannot read {path} (exit {r.returncode})")


def md5(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def mid_frame(path: str) -> bytes:
    dur = probe_duration(path)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        tmp = tf.name
    try:
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{dur / 2:.2f}", "-i", path,
                        "-frames:v", "1", tmp], check=True)
        with open(tmp, "rb") as fh:
            return fh.read()
    finally:
        os.unlink(tmp)


def hamming(a: str, b: str) -> int:
    return sum(x != y for x, y in zip(a, b))


def load_short_ids(channel: str) -> dict[str, dict]:
    _, ledger_rel = CHANNELS[channel]
    with open(os.path.join(ROOT, ledger_rel), encoding="utf-8") as fh:
        return json.load(fh)["shorts"]


def load_compilations(channel: str) -> dict:
    path = os.path.join(ROOT, f"content/{CHANNELS[channel][0]}_compilations.json")
    if not os.path.exists(path):
        return {"channel": channel, "compilations": []}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def used_ids(comp: dict) -> set[str]:
    out: set[str] = set()
    for c in comp.get("compilations", []):
        out.update(str(x) for x in c.get("shorts", []))
    return out


def collect(shorts_dir: str, ledger: dict[str, dict]) -> list[tuple[str, str, str]]:
    """(ledger key, video_id, mp4 path) for every built Short found on disk."""
    rows = []
    for path in sorted(glob.glob(os.path.join(shorts_dir, "**", "*.mp4"), recursive=True)):
        if os.path.basename(path).startswith(("_", ".")) or "/compile" in path:
            continue
        key = None
        for part in reversed(os.path.abspath(path).split(os.sep)):
            if part in ledger:
                key = part
                break
        stem = os.path.splitext(os.path.basename(path))[0]
        # make_short writes work/<ch>_shorts/<sid>/short_<sid>.mp4; the ledger key is <sid>.
        candidates = (stem, stem.split("short_")[-1])
        if key is None:
            for cand in candidates:
                if cand in ledger:
                    key = cand
                    break
        rows.append((key or stem, (ledger.get(key or "", {}) or {}).get("video_id", ""), path))
    return rows


def check(rows, already: set[str], min_shorts: int, allow_few: bool, max_phash: int) -> list[str]:
    """Every reason to refuse, all at once -- a guard that stops at the first reason
    teaches nobody the state of the library."""
    from upload_gate import phash_bytes  # the repo's one picture-identity hash

    problems = []
    if len(rows) < min_shorts and not allow_few:
        problems.append(f"only {len(rows)} Short(s) on disk, --min-shorts is {min_shorts}")
    seen_ids, seen_md5, phash_rows = {}, {}, []
    for key, vid, path in rows:
        if vid and vid in already:
            problems.append(f"Short {vid} was already used by an earlier compilation")
        if vid and vid in seen_ids:
            problems.append(f"Short {vid} appears twice ({seen_ids[vid]} and {path})")
        seen_ids[vid] = path
        digest = md5(path)
        if digest in seen_md5:
            problems.append(f"byte-identical segments: {path} == {seen_md5[digest]}")
        seen_md5[digest] = path
        try:
            ph = phash_bytes(mid_frame(path))
        except Exception as e:  # noqa: BLE001
            problems.append(f"BLIND: cannot hash a frame of {path}: {e}")
            continue
        for other_ph, other_path in phash_rows:
            if hamming(ph, other_ph) <= max_phash:
                problems.append(f"same picture twice: {path} ~ {other_path} "
                                f"(dHash distance {hamming(ph, other_ph)} <= {max_phash})")
        phash_rows.append((ph, path))
    return problems


def ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def write_intro_ass(path: str, title: str, seconds: float) -> None:
    """Thai must go through libass: drawtext does not shape Thai vowels (repo trap)."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n"
                 "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, "
                 "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
                 "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                 "Style: T,Noto Sans Thai,86,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,"
                 "1,4,2,5,120,120,0,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, "
                 "MarginL, MarginR, MarginV, Effect, Text\n")
        fh.write(f"Dialogue: 0,0:00:00.00,0:00:{seconds:05.2f},T,,0,0,0,,"
                 f"{{\\fad(300,300)}}{ass_escape(title)}\n")


def build(rows, out: str, title: str | None, bed: str | None, work: str) -> dict:
    n = len(rows)
    durs = [probe_duration(p) for _, _, p in rows]
    total = INTRO_S + sum(durs) - n * XFADE
    tmp_intro = os.path.join(work, "intro.mp4")
    still = os.path.join(work, "intro.png")
    first = rows[0][2]
    subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{durs[0] / 2:.2f}", "-i", first,
                    "-frames:v", "1", still], check=True)
    intro_vf = ("scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
                "boxblur=30:2,eq=brightness=-0.06,fps=30")
    if title:
        ass = os.path.join(work, "intro.ass")
        write_intro_ass(ass, title, INTRO_S)
        intro_vf += f",subtitles={ass}"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-loop", "1", "-t", f"{INTRO_S}", "-i", still,
                    "-vf", intro_vf + ",format=yuv420p",
                    "-r", "30", "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "20", tmp_intro], check=True)

    inputs = ["-i", tmp_intro] + sum([["-i", p] for _, _, p in rows], [])
    parts = ["[0:v]setsar=1,fps=30[i0]"]
    for i in range(1, n + 1):
        parts.append(f"[{i}:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
                     f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=30[v{i}]")
    offsets, chain = [], []
    acc = INTRO_S
    prev = "i0"
    for i in range(1, n + 1):
        acc += durs[i - 1] - XFADE
        offsets.append(round(acc, 3))
        out_lbl = f"x{i}"
        parts.append(f"[{prev}][v{i}]xfade=transition=fade:duration={XFADE}:offset={offsets[-1]}[{out_lbl}]")
        prev = out_lbl
        chain.append(out_lbl)
    parts.append(f"[{prev}]format=yuv420p[vout]")

    for i in range(1, n + 1):
        parts.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
    amix_in = "".join(f"[a{i}]" for i in range(1, n + 1))
    parts.append(f"{amix_in}amix=inputs={n}:duration=longest:normalize=0,adelay={int(INTRO_S*1000)}|"
                 f"{int(INTRO_S*1000)},apad[aout]")
    cmd = [FFMPEG, "-v", "error", "-y"] + inputs
    if bed:
        cmd += ["-stream_loop", "-1", "-i", bed]
        parts.append(f"[{n+1}:a]volume=-{BED_UNDER_VOICE_DB}dB,aresample=48000,"
                     f"aformat=channel_layouts=stereo[bed]")
        parts.append("[aout][bed]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-2:LRA=9[afin]")
    else:
        parts.append("[aout]loudnorm=I=-14:TP=-2:LRA=9[afin]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]", "-map", "[afin]",
            "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "21",
            "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-ac", "2", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    return {"duration_s": round(probe_duration(out), 2),
            "shorts": [vid or key for key, vid, _ in rows],
            "segments": [os.path.relpath(p, ROOT) for _, _, p in rows]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True, choices=sorted(CHANNELS))
    ap.add_argument("--shorts-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default=None)
    ap.add_argument("--bed", default=None)
    ap.add_argument("--min-shorts", type=int, default=5)
    ap.add_argument("--max-phash-distance", type=int, default=6)
    ap.add_argument("--allow-few", action="store_true", help="rehearsal only: build with fewer than --min-shorts")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    for tool in (FFMPEG, FFPROBE):
        if not (os.path.isabs(tool) and os.path.exists(tool)) and not shutil.which(tool):
            print(f"BLIND: {tool} not found (install static-ffmpeg or put ffmpeg on PATH)",
                  file=sys.stderr)
            return 2

    ledger = load_short_ids(a.channel)
    rows = collect(a.shorts_dir, ledger)
    comp = load_compilations(a.channel)
    already = used_ids(comp)

    # A Short that already paid for itself in a compilation is not a candidate again.
    rows = [r for r in rows if not (r[1] and r[1] in already)]
    problems = check(rows, already, a.min_shorts, a.allow_few, a.max_phash_distance)
    if problems:
        for p in problems:
            print(f"REFUSE: {p}", file=sys.stderr)
        return 1
    print(f"candidates: {len(rows)} Short(s) -> {a.out}")
    if a.dry_run:
        return 0

    work = tempfile.mkdtemp(prefix="compile_")
    try:
        info = build(rows, a.out, a.title, a.bed, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    comp["compilations"].append({
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "out": os.path.relpath(a.out, ROOT), **info})
    path = os.path.join(ROOT, f"content/{CHANNELS[a.channel][0]}_compilations.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(comp, fh, ensure_ascii=False, indent=2)
    print(f"built {info['duration_s']}s from {len(rows)} Shorts -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
