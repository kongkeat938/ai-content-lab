#!/usr/bin/env python3
"""3D motion renderer — the channel's picture is a ray-marched tunnel, not a card.

K, 2026-12-11: the channel changes direction — the picture must be 3D motion, in
4K, with 4K-grade sound. The moving-gradient base the kinetic engine used reads
as flat next to a real camera flight, and the panel verdict of 2026-11-16 said a
low-motion picture is what makes a long file look like reused content.

How the picture is made (measured on this 4-vCPU box, 2026-12-11):
  * `yt3d_raymarch.c` is a signed-distance marcher compiled with `gcc -O3 -fopenmp`.
    EEVEE hangs on llvmpipe, moderngl EGL segfaults, and Blender Cycles costs
    112 s/frame at 2160p; this costs 2.7 s/frame at 3840x2160 on 4 cores.
  * The scene is a ring tunnel whose centre bends with z, so the camera flies a
    curve; rings are tilted ellipses, which is what makes depth read on a still.
  * The camera's z is taken modulo the loop, so the last frame joins the first:
    `-stream_loop -1` repeats it without a visible cut.

Sound: the narration comes from make_compilation.py (24 kHz TTS source). The
output is 48 kHz stereo, loudness-normalised to -14 LUFS with true peak <= -1.5
dBTP — that is the highest the platform accepts, and the source cannot carry more
detail than the TTS has. The pipeline says so instead of implying 4K audio.

Usage:
    python3 scripts/make_3d_video.py --audio compilation.mp3 \
        --timing compilation.mp3.timing.json --out video.mp4 \
        --title "แก้ปัญหาอย่างมีหลักฐาน 12 เรื่อง"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import make_kinetic_video as mkv  # noqa: E402  -- captions, already 4K-tuned
import video_grade  # noqa: E402

W, H, FPS = video_grade.W, video_grade.H, video_grade.FPS
BRAND = "PCSEV"
FONT_DIR = os.path.join(ROOT, "assets", "fonts")


def run(cmd: list, **kw) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, **kw)
    if p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(cmd)}\n{p.stderr[-3000:]}")
    return p


def probe(path: str) -> dict:
    p = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path])
    return json.loads(p.stdout)


def build_marcher(work: str) -> str:
    src = os.path.join(HERE, "yt3d_raymarch.c")
    binary = os.path.join(work, "yt3d_raymarch")
    if os.path.exists(binary) and os.path.getmtime(binary) > os.path.getmtime(src):
        return binary
    run(["gcc", "-O3", "-fopenmp", "-o", binary, src, "-lm"])
    return binary


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def reusable_loop(loop: str, params: dict, src: str) -> bool:
    """A loop is reusable only if the renderer and every parameter match.

    Compared by content hash: a fresh checkout rewrites every file, so the old
    mtime rule could never pass on CI and every run re-rendered 40 minutes of
    loop that the cache had just restored (measured 2026-12-13).
    """
    side = loop + ".json"
    if not (os.path.exists(loop) and os.path.exists(side)):
        return False
    try:
        meta = json.load(open(side))
    except (OSError, ValueError):
        return False
    if meta.get("src_sha256"):
        return (all(meta.get(k) == v for k, v in params.items())
                and meta["src_sha256"] == _sha256(src))
    if os.path.getmtime(loop) < os.path.getmtime(src):
        return False
    return meta == params


def render_loop(binary: str, work: str, seconds: float, w: int, h: int, fps: int,
                chunk: int = 40, src: str = "") -> str:
    """Render the loop in chunks, encoding each chunk, so disk stays bounded.

    A 4K PPM frame is 24 MB; keeping a whole 24-second loop (720 frames) on disk
    would be 17 GB. Chunking caps it at ~1 GB and turns the frames into H.264 as
    it goes, which also means a runner that dies mid-render leaves usable work.
    """
    frames_dir = os.path.join(work, "frames3d")
    os.makedirs(frames_dir, exist_ok=True)
    total = int(seconds * fps)
    parts = []
    t0 = time.time()
    for first in range(0, total, chunk):
        count = min(chunk, total - first)
        run([binary, "--out", frames_dir, "--w", str(w), "--h", str(h),
             "--fps", str(fps), "--seconds", str(seconds),
             "--first", str(first), "--count", str(count)])
        part = os.path.join(work, f"loop_part_{first:05d}.mp4")
        run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
             "-start_number", str(first), "-i", os.path.join(frames_dir, "f%05d.ppm"),
             "-frames:v", str(count), "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "16", "-pix_fmt", "yuv420p",
             "-color_range", "tv", "-colorspace", "bt709",
             "-color_primaries", "bt709", "-color_trc", "bt709",
             "-r", str(fps), part])
        parts.append(part)
        for f in os.listdir(frames_dir):
            os.remove(os.path.join(frames_dir, f))
        done = first + count
        rate = done / max(1e-6, time.time() - t0)
        print(f"  3d frames {done}/{total}  {rate:.2f} fps  {time.time() - t0:.0f}s", flush=True)

    loop = os.path.join(work, "loop3d.mp4")
    listing = os.path.join(work, "loop3d_parts.txt")
    # The concat demuxer resolves entries relative to the LIST's directory, so a
    # relative path is silently prefixed twice and nothing opens (measured on the
    # runner 2026-12-11: "Impossible to open .../work3d/work/pcsev/...").
    with open(listing, "w") as f:
        for p in parts:
            f.write(f"file '{os.path.abspath(p)}'\n")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", listing, "-c", "copy", loop])
    for p in parts:
        os.remove(p)
    with open(loop + ".json", "w") as f:
        json.dump({"seconds": seconds, "w": w, "h": h, "fps": fps,
                   "src_sha256": _sha256(src) if src else ""}, f)
    return loop


def measure_loudness(path: str) -> dict:
    p = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path,
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL)
    txt = p.stderr
    start = txt.rfind("{")
    end = txt.rfind("}")
    if start < 0 or end < 0:
        return {}
    try:
        return json.loads(txt[start:end + 1])
    except json.JSONDecodeError:
        return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--timing", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--work", default="")
    ap.add_argument("--loop-seconds", type=float, default=24.0)
    ap.add_argument("--w", type=int, default=W)
    ap.add_argument("--h", type=int, default=H)
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--chapters", default=None,
                    help="JSON plan from build_night: one card per narration beat")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--keep-loop", action="store_true")
    a = ap.parse_args()

    work = a.work or os.path.join(os.path.dirname(os.path.abspath(a.out)), "work3d")
    os.makedirs(work, exist_ok=True)

    info = probe(a.audio)
    total = float(info["format"]["duration"])

    print(f"3d: building the marcher", flush=True)
    binary = build_marcher(work)
    loop = os.path.join(work, "loop3d.mp4")
    params = {"seconds": a.loop_seconds, "w": a.w, "h": a.h, "fps": a.fps}
    src = os.path.join(HERE, "yt3d_raymarch.c")
    if reusable_loop(loop, params, src):
        print(f"3d: reusing the rendered loop "
              f"({os.path.getsize(loop) // 2 ** 20} MB, same source and params)", flush=True)
    else:
        print(f"3d: rendering {a.loop_seconds:g}s loop at {a.w}x{a.h} {a.fps}fps", flush=True)
        loop = render_loop(binary, work, a.loop_seconds, a.w, a.h, a.fps, src=src)

    filters = []
    if not a.no_captions:
        lines = mkv.load_lines(a.timing, total)
        ass_path = os.path.join(work, "caps.ass")
        with open(ass_path, "w", encoding="utf-8") as f:
            f.write(mkv.build_ass(lines, total, a.title, BRAND))
        ass_arg = ass_path.replace("\\", "/").replace(":", "\\:")
        fonts = FONT_DIR.replace("\\", "/").replace(":", "\\:")
        filters.append(f"subtitles='{ass_arg}':fontsdir='{fonts}'")
    filters.append("noise=alls=2:allf=t+u")
    vf = ",".join(filters)

    # The master ships as a GitHub release asset, and that API refuses anything at
    # or above 2 GiB ("size must be less than 2147483648", measured 2026-12-12 on a
    # 2.9 GB 4K file). Cap the bitrate from the real duration so a longer set can
    # never silently outgrow the rail.
    cap_bytes = 1_900_000_000
    video_kbps = max(2500, int(cap_bytes * 8 / total / 1000) - 400)
    print(f"3d: encoding at <= {video_kbps} kbps for {total:.0f}s", flush=True)

    # One pass of loudnorm in dynamic mode, then a measured check below: the check
    # is what makes the claim, not the filter's intention.
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-stream_loop", "-1", "-i", loop, "-i", a.audio,
           "-map", "0:v:0", "-map", "1:a:0", "-t", f"{total:.3f}",
           "-vf", vf,
           "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-tune", "grain",
           "-maxrate", f"{video_kbps}k", "-bufsize", f"{video_kbps * 2}k",
           "-pix_fmt", "yuv420p", "-r", str(a.fps),
           # Tag the range explicitly: an untagged 4K file reads as color_range=None
           # and verify_night.py fails it (measured on the runner 2026-12-11).
           "-color_range", "tv", "-colorspace", "bt709",
           "-color_primaries", "bt709", "-color_trc", "bt709",
           # verify_night.py holds true peak at -3.0 dBFS, stricter than the -1.5
           # delivery spec; normalise to -3.5 so the rail's own gate passes.
           "-af", "loudnorm=I=-14:TP=-3.5:LRA=11",
           "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
           "-movflags", "+faststart", a.out]
    chapters = []
    if a.chapters and os.path.exists(a.chapters):
        chapters = [c for c in json.load(open(a.chapters, encoding="utf-8"))
                    if os.path.exists(c.get("image", ""))]
    print(f"3d: encoding at <= {video_kbps} kbps for {total:.0f}s "
          f"({len(chapters)} chapter cards)", flush=True)
    if chapters:
        # One picture owner: the kinetic build owns captions and the chapter
        # layer, the 3D render only supplies the moving base. A bare loop scored
        # 3/5 with the channel's review gate ("does not match the content");
        # cards on the tunnel keep the beat-by-beat tie-in that scored 4+.
        mkv.build(a.audio, a.timing or None, a.out, a.title, BRAND,
                  crf=18, preset="fast", chapters=chapters, base_video=loop,
                  max_kbps=video_kbps, grain=2, tune="grain")
    else:
        run(cmd)

    st = probe(a.out)
    v = next(s for s in st["streams"] if s["codec_type"] == "video")
    au = next((s for s in st["streams"] if s["codec_type"] == "audio"), None)
    loud = measure_loudness(a.out)
    report = {
        "out": a.out,
        "width": v["width"], "height": v["height"],
        "fps": v["r_frame_rate"], "pix_fmt": v["pix_fmt"],
        "color_range": v.get("color_range"),
        "duration_sec": round(float(st["format"]["duration"]), 2),
        "video_bitrate": v.get("bit_rate"),
        "audio": None if au is None else {
            "codec": au["codec_name"], "sample_rate": au["sample_rate"],
            "channels": au["channels"],
        },
        "loudness": {k: loud.get(k) for k in ("input_i", "input_tp", "input_lra", "input_thresh")},
        "loop_seconds": a.loop_seconds,
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))

    # Contract (owner yt938_2_4k_master.probe): 3840x2160, 30 fps, yuv420p, stereo
    # 48 kHz, -14 LUFS, <= -3.0 dBFS true peak (verify_night.py TP_MAX). Fail closed.
    problems = []
    if (a.w, a.h) == (3840, 2160):
        if v["width"] != 3840 or v["height"] != 2160:
            problems.append(f"not 4K: {v['width']}x{v['height']}")
    if v["pix_fmt"] != "yuv420p":
        problems.append(f"pix_fmt {v['pix_fmt']}")
    if v.get("color_range") not in ("tv", "limited"):
        problems.append(f"color_range {v.get('color_range')}")
    if v["r_frame_rate"] not in ("30/1", "30000/1001"):
        problems.append(f"fps {v['r_frame_rate']}")
    if au is None or au["channels"] != 2 or au["sample_rate"] != "48000":
        problems.append("audio is not 48 kHz stereo")
    try:
        i = float(loud.get("input_i"))
        tp = float(loud.get("input_tp"))
        if not (-15.5 <= i <= -12.5):
            problems.append(f"loudness {i} LUFS")
        if tp > -3.0:
            problems.append(f"true peak {tp} dBFS (verify_night.py holds -3.0)")
    except (TypeError, ValueError):
        problems.append("loudness could not be measured")
    if os.path.getsize(a.out) >= 2 ** 31:
        problems.append(f"{os.path.getsize(a.out)} bytes will not fit a release asset")
    if problems:
        print("3D CONTRACT FAILED: " + "; ".join(problems), file=sys.stderr)
        return 1
    if not a.keep_loop:
        # The loop is the expensive part (45 min at 4K) and it is a pure function of
        # the C source and the params, so it outlives the build and the cache saves it.
        shutil.rmtree(os.path.join(work, "frames3d"), ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
