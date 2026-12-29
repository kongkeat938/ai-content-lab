#!/usr/bin/env python3
"""Motion for a still: one Wikimedia image becomes several shots, never one long slide.

Measured 2026-12-29: `af_longform_build.py` carried one image per section, so the shot length *was*
the section length -- 42 s per still on `ramakien_04` (1015 s / 24 sections) and ~19 s on the
178-room episode -- and the channel's long-form median `keep_2min` is 0 %. The 8 % push that was
already there is not the problem; the absence of cuts is.

This module owns the shot plan and the ffmpeg strings. `af_longform_build.py` imports it, so there is
one owner for the concern (the inline copy it used to carry is gone).

    python3 scripts/af_mural_motion.py --image mural.jpg --duration 22 --out shot.mp4
    python3 scripts/af_mural_motion.py --image mural.jpg --duration 22 --focus 0.35,0.45 --json

Rules:
  * no shot is longer than MAX_SHOT_SEC (7 s); n = ceil(duration / 7) so 22 s is 4 shots of 5.5 s
  * presets rotate wide_zoom_in -> detail_focus -> pan_l2r -> zoom_out_reveal, never the same twice
  * the source is upscaled BEFORE zoompan: zoompan on the original steps in whole pixels and reads
    as a jitter, which is the artefact the reviewer calls "ภาพสั่น"
  * `vignette` only on detail_focus, so the spotlight means something
  * an image narrower than LOW_RES_PX caps the zoom at 1.08, because a bigger push only magnifies
    the resampling
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys

MAX_SHOT_SEC = 7.0
FAST_FPS = 24
FAST_PRESCALE = (2560, 1440)
FADE_SEC = 0.25
XFADE_SEC = 0.35
OUT_W, OUT_H, FPS = 1920, 1080, 30
UPSCALE_W, UPSCALE_H = 3840, 2160
LOW_RES_PX = 1600
LOW_RES_MAX_ZOOM = 1.08

PRESETS = ("wide_zoom_in", "detail_focus", "pan_l2r", "zoom_out_reveal")


def num_shots(duration: float, max_shot: float = MAX_SHOT_SEC) -> int:
    """ceil, so every shot is at or under the cap (22 s -> 4 shots of 5.5 s)."""
    if duration <= 0:
        return 1
    return max(1, math.ceil(duration / max_shot))


def plan(duration: float, focus: tuple[float, float] | None = None,
         presets: tuple[str, ...] = PRESETS, max_shot: float = MAX_SHOT_SEC) -> list[dict]:
    """The shots for one image: [{preset, t0, t1, focus_x, focus_y, seconds}]."""
    n = num_shots(duration, max_shot)
    step = duration / n
    out = []
    for i in range(n):
        preset = presets[i % len(presets)]
        if preset == "detail_focus":
            fx, fy = focus if focus else (0.15, 0.35)
        elif preset == "zoom_out_reveal":
            fx, fy = focus if focus else (0.65, 0.45)
        else:
            fx, fy = 0.5, 0.5
        out.append({"preset": preset, "t0": i * step, "t1": (i + 1) * step,
                    "focus_x": fx, "focus_y": fy, "seconds": step})
    return out


def filter_for(shot: dict, src_w: int = UPSCALE_W, out_w: int = OUT_W, out_h: int = OUT_H,
               fps: int = FPS, upscale: tuple[int, int] = (UPSCALE_W, UPSCALE_H)) -> str:
    """The ffmpeg filter for one shot. Upscale first, then zoompan, then the optional vignette."""
    frames = max(2, int(round(shot["seconds"] * fps)))
    fx, fy = shot.get("focus_x", 0.5), shot.get("focus_y", 0.5)
    cap = LOW_RES_MAX_ZOOM if src_w < LOW_RES_PX else None
    preset = shot["preset"]
    if preset == "wide_zoom_in":
        z0, z1 = 1.00, 1.15
        x_expr, y_expr = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    elif preset == "detail_focus":
        z0, z1 = 1.10, 1.25
        x_expr, y_expr = f"(iw-iw/zoom)*{fx:.4f}", f"(ih-ih/zoom)*{fy:.4f}"
    elif preset == "pan_l2r":
        z0, z1 = 1.20, 1.20
        x_expr, y_expr = "(iw-iw/zoom)*(on/%d)" % frames, "(ih-ih/zoom)/2"
    elif preset == "zoom_out_reveal":
        z0, z1 = 1.20, 1.05
        x_expr, y_expr = f"(iw-iw/zoom)*{fx:.4f}", f"(ih-ih/zoom)*{fy:.4f}"
    elif preset == "legacy_push":
        # The pre-2026-12-29 look: an 8 % push with the frame drifting sideways. Kept because
        # `--shot-sec 0` must reproduce the old output exactly, not approximately.
        z0, z1 = 1.00, 1.08
        d = f"min(t/{shot['seconds']:.3f},1)"
        if shot.get("reverse"):
            d = f"(1-{d})"
        x_expr, y_expr = f"(iw-iw/zoom)*{d}", "(ih-ih/zoom)/2"
    else:
        raise ValueError(f"unknown preset {preset!r}")
    if cap is not None:
        z0, z1 = min(z0, cap), min(z1, cap)
    z = f"{z0:.3f}+({z1 - z0:+.3f})*(on/{frames})"
    chain = (f"scale={upscale[0]}:{upscale[1]}:force_original_aspect_ratio=increase,"
             f"crop={upscale[0]}:{upscale[1]},"
             f"zoompan=z='{z}':x='{x_expr}':y='{y_expr}':d={frames}:"
             f"s={out_w}x{out_h}:fps={fps}")
    if preset == "detail_focus":
        chain += ",vignette=angle=PI/5"
    return chain + ",format=yuv420p"


def prescale(image: str, size: tuple[int, int] = FAST_PRESCALE, cache_dir: str = "") -> str:
    """One decode of the original per image, shared by every shot cut from it.

    A Commons original is 5-20 MB; letting four shots decode it four times is the cheapest
    waste in the whole render. The cache key is the source's size+mtime, so a re-run reuses it.
    """
    cache = cache_dir or os.path.join(os.path.dirname(os.path.abspath(image)), ".motion_cache")
    os.makedirs(cache, exist_ok=True)
    st = os.stat(image)
    out = os.path.join(cache, f"{os.path.basename(image)}.{st.st_size}.{int(st.st_mtime)}."
                              f"{size[0]}x{size[1]}.jpg")
    if os.path.exists(out) and os.path.getsize(out) > 0:
        return out
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", image, "-vf",
                    f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,"
                    f"crop={size[0]}:{size[1]}", "-q:v", "2", out],
                   check=True, stdin=subprocess.DEVNULL)
    return out


def _render_one(job: dict) -> str:
    """One shot, one process, one thread: the parallelism is across shots, not inside ffmpeg."""
    dur = job["seconds"]
    vf = (f"zoompan=z='{job['z']}':x='{job['x']}':y='{job['y']}':d={job['frames']}:"
          f"s={job['out_w']}x{job['out_h']}:fps={job['fps']}")
    if job["vignette"]:
        vf += ",vignette=angle=PI/5"
    vf += (f",fade=t=in:st=0:d={FADE_SEC},fade=t=out:st={max(dur - FADE_SEC, 0):.3f}:d={FADE_SEC},"
           f"format=yuv420p")
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-threads", "1", "-loop", "1",
                    "-i", job["src"], "-t", f"{dur:.3f}", "-vf", vf,
                    "-c:v", "libx264", "-preset", "superfast", "-crf", "23",
                    "-tune", "stillimage", "-r", str(job["fps"]),
                    # A JPEG source carries the full-range tag, and ffmpeg versions disagree on
                    # whether format=yuv420p clears it: the runner's ffmpeg 6 emitted yuvj420p where
                    # this box's 7 emitted yuv420p (measured 2026-12-29, ledger-lint 74974bc7).
                    # -c copy concat needs the parameters to match exactly, so pin them here.
                    "-pix_fmt", "yuv420p", "-color_range", "tv",
                    "-video_track_timescale", str(job["fps"] * 1000), "-an", job["out"]],
                   check=True, stdin=subprocess.DEVNULL)
    return job["out"]


def ffmpeg_available() -> bool:
    return bool(shutil.which("ffmpeg")) or os.path.exists("/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffmpeg")


def ffmpeg() -> str:
    for name in ("ffmpeg",):
        p = shutil.which(name)
        if p:
            return p
    static = "/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffmpeg"
    if os.path.exists(static):
        return static
    raise SystemExit("2: no ffmpeg on this box")


def ffprobe() -> str:
    p = shutil.which("ffprobe")
    if p:
        return p
    static = "/tmp/remediation/ffmpeg-7.0.2-amd64-static/ffprobe"
    if os.path.exists(static):
        return static
    raise SystemExit("2: no ffprobe on this box")


def probe(path: str, entries: str = "stream=width,height") -> dict:
    r = subprocess.run([ffprobe(), "-v", "error", "-select_streams", "v:0",
                        "-show_entries", entries, "-of", "json", path],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout or "{}")


def render(image: str, duration: float, out: str, focus: tuple[float, float] | None = None,
           upscale: tuple[int, int] = (UPSCALE_W, UPSCALE_H), workdir: str = "",
           out_size: tuple[int, int] = (OUT_W, OUT_H)) -> dict:
    """Render `duration` seconds of motion from one still, with the shots joined by a short fade."""
    src = probe(image).get("streams", [{}])[0]
    src_w = int(src.get("width") or 0)
    shots = plan(duration, focus)
    tmp = workdir or os.path.join(os.path.dirname(os.path.abspath(out)), ".motion_tmp")
    os.makedirs(tmp, exist_ok=True)
    parts = []
    for i, shot in enumerate(shots):
        # xfade eats XFADE_SEC per join, so every shot but the last carries that extra time back.
        pad = XFADE_SEC if i < len(shots) - 1 else 0.0
        seg = os.path.join(tmp, f"shot{i:02d}.mp4")
        subprocess.run([ffmpeg(), "-y", "-v", "error", "-loop", "1", "-i", image,
                        "-t", f"{shot['seconds'] + pad:.3f}",
                        "-vf", filter_for({**shot, "seconds": shot["seconds"] + pad}, src_w,
                                          out_w=out_size[0], out_h=out_size[1]),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-an", seg],
                       check=True, stdin=subprocess.DEVNULL)
        parts.append(seg)
    if len(parts) == 1:
        shutil.copy(parts[0], out)
    else:
        cmd = [ffmpeg(), "-y", "-v", "error"]
        for p in parts:
            cmd += ["-i", p]
        chain, offset = [], 0.0
        prev = "0:v"
        for i in range(1, len(parts)):
            offset += shots[i - 1]["seconds"]
            lbl = f"v{i}"
            chain.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={XFADE_SEC}:"
                         f"offset={offset:.3f}[{lbl}]")
            prev = lbl
        cmd += ["-filter_complex", ";".join(chain), "-map", f"[{prev}]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-an", out]
        subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    got = float(probe(out, "format=duration").get("format", {}).get("duration") or 0)
    return {"image": image, "src_width": src_w, "shots": shots, "out": out, "duration": got}


def render_fast(image: str, duration: float, out: str,
                focus: tuple[float, float] | None = None,
                out_size: tuple[int, int] = (OUT_W, OUT_H), fps: int = FAST_FPS,
                audio: str = "", workdir: str = "", workers: int = 0,
                prescale_size: tuple[int, int] = FAST_PRESCALE) -> dict:
    """Pre-scale once, render the shots in parallel, join them with -c copy, mux audio in one pass."""
    from concurrent.futures import ProcessPoolExecutor

    src = probe(image).get("streams", [{}])[0]
    src_w = int(src.get("width") or 0)
    pre = prescale(image, prescale_size, os.path.join(workdir, "cache") if workdir else "")
    shots = plan(duration, focus, max_shot=MAX_SHOT_SEC)
    jobs = []
    for i, shot in enumerate(shots):
        chain = filter_for(shot, src_w=src_w, out_w=out_size[0], out_h=out_size[1], fps=fps)
        # filter_for returns upscale+zoompan+vignette+format; the fast path feeds it the
        # pre-scaled copy, so the upscale step is already done once per image.
        body = chain.split(",format=yuv420p")[0]
        body = body.replace(f"scale={UPSCALE_W}:{UPSCALE_H}:force_original_aspect_ratio=increase,",
                            "").replace(f"crop={UPSCALE_W}:{UPSCALE_H},", "")
        z = body.split("zoompan=z='")[1].split("':")[0]
        x = body.split(":x='")[1].split("':")[0]
        y = body.split(":y='")[1].split("':")[0]
        frames = int(body.split(":d=")[1].split(":")[0])
        jobs.append({"src": pre, "seconds": shot["seconds"], "out": os.path.join(workdir, f"f{i:02d}.mp4"),
                     "z": z, "x": x, "y": y, "frames": frames, "vignette": "vignette" in body,
                     "out_w": out_size[0], "out_h": out_size[1], "fps": fps})
    n = workers or (os.cpu_count() or 2)
    with ProcessPoolExecutor(max_workers=max(1, min(n, len(jobs)))) as ex:
        parts = list(ex.map(_render_one, jobs))
    lst = os.path.join(workdir, "shots.txt")
    with open(lst, "w") as fh:
        for p in parts:
            fh.write(f"file '{p}'\n")
    cmd = [ffmpeg(), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst]
    if audio:
        cmd += ["-i", audio, "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest"]
    else:
        cmd += ["-c:v", "copy"]
    cmd.append(out)
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    got = float(probe(out, "format=duration").get("format", {}).get("duration") or 0)
    return {"image": image, "src_width": src_w, "shots": shots, "out": out, "duration": got,
            "workers": max(1, min(n, len(jobs))), "prescaled": pre}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--duration", type=float, required=True, help="narration length of this section")
    ap.add_argument("--out", required=True)
    ap.add_argument("--focus", default="", help="focus_x,focus_y in 0..1")
    ap.add_argument("--upscale", default=f"{UPSCALE_W}x{UPSCALE_H}",
                    help="pre-zoompan size; 2560x1440 halves the render time")
    ap.add_argument("--fast", action="store_true", help="parallel shots + -c copy concat (24 fps)")
    ap.add_argument("--audio", default="", help="narration to mux in the same pass")
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--burn-subs", default="", help=".ass file to burn into the output")
    ap.add_argument("--fonts-dir", default="assets/fonts")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    focus = None
    if a.focus:
        fx, fy = (float(v) for v in a.focus.split(","))
        focus = (fx, fy)
    uw, uh = (int(v) for v in a.upscale.lower().split("x"))
    if a.fast:
        import tempfile
        r = render_fast(a.image, a.duration, a.out, focus, out_size=(uw, uh) if a.upscale else (OUT_W, OUT_H),
                        audio=a.audio, workdir=tempfile.mkdtemp(prefix="motion_fast_"), workers=a.workers)
    else:
        r = render(a.image, a.duration, a.out, focus, (uw, uh))
    if a.burn_subs:
        # The subtitle module owns the burn (font, fontsdir, encoder params); this flag only
        # exposes it where the clip is assembled.
        import af_thai_subtitles as subs
        burned = os.path.splitext(a.out)[0] + "_subs.mp4"
        subs.burn(a.out, a.burn_subs, burned, a.fonts_dir)
        print(f"subtitles burned -> {burned}")
        r["burned"] = burned
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
    else:
        print(f"{len(r['shots'])} shots, {r['duration']:.2f} s -> {r['out']}")
        for s in r["shots"]:
            print(f"  {s['preset']:16s} {s['seconds']:.2f}s focus=({s['focus_x']:.2f},{s['focus_y']:.2f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
