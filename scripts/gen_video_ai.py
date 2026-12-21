#!/usr/bin/env python3
"""Real text-to-video: motion that a model invents, not a pan over a still.

Every picture route we have (SD-Turbo, Pollinations, generative_art) ends in a
photo, and `make_motion_short.py` moves the camera over it. That reads as a still
with a zoom. This rail asks a video model for the motion itself.

Route measured live 2026-12-19 in this pod (4 cores, no GPU), free, no account:

  * Space `Lightricks/ltx-video-distilled` (LTX 0.9.8 13B distilled), called with
    `gradio_client` against the public `/text_to_video` endpoint.
  * 512x896, 2 s -> 9.8 s wall, 512x896 h264 30 fps, 1.90 s, 57 frames.
  * 720x1280, 3 s -> 16.0 s wall, 2.97 s, 89 frames.
  * The ZeroGPU allowance is per IP and finite: after ~2-4 calls the Space answers
    "You have exceeded your ZeroGPU quota". That is a quota wall, not a code bug,
    so this rail exits 4 and writes NO file instead of retrying forever.
  * Largest side the Space accepts is 1280, so a shot is 720x1280 (9:16), not 4K.
    It is a motion INSERT for the 4K timeline, never a 4K master -- `upload_gate`
    still refuses it as a master, and it should.

A shot that comes back frozen (a still the model did not animate) is refused: the
frame-diff mean must clear MOTION_FLOOR. Measured: candle flame 5.55, slow aerial
drift 0.62, a `-loop 1` still 0.00.

    python3 scripts/gen_video_ai.py \
        --prompt "smoke drifting from incense in a dark Thai temple hall" \
        --prompt "mist moving between mountain ridges at sunrise" \
        --seconds 3 --audio assets/music/bed-calm.mp3 --out work/genvideo/demo.mp4

Exit: 0 built, 3 stopped (`content/STOP`), 4 Space refused (quota), 5 a shot
failed verification, 6 the join failed. A partial set never ships.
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
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import clip_standard as CS  # noqa: E402  (frame-diff / shot measurement)
import kill_switch  # noqa: E402  (the kill switch every rail honours)

SPACE = "Lightricks/ltx-video-distilled"
MAX_SIDE = 1280            # the Space's own slider ceiling
W, H, FPS = 720, 1280, 30  # 9:16, the Shorts frame
MOTION_FLOOR = 0.15
MIN_SECONDS = 1.0
TARGET_LUFS = -14.0
NEGATIVE = ("worst quality, inconsistent motion, blurry, jittery, distorted, "
            "text, watermark, deformed face, extra limbs")

EXIT_STOPPED, EXIT_REFUSED, EXIT_SHOT, EXIT_JOIN = 3, 4, 5, 6


def run(cmd: list, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True, text=True,
                   stdin=subprocess.DEVNULL, **kw)


def probe(path: str) -> dict:
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height,nb_frames:format=duration",
               "-of", "json", path]).stdout
    d = json.loads(out)
    st = d["streams"][0]
    return {"w": int(st["width"]), "h": int(st["height"]),
            "frames": int(st.get("nb_frames") or 0),
            "dur": float(d["format"]["duration"])}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Refused(RuntimeError):
    """The Space itself said no (quota / gated / down) -- not our bug."""


class ShotFailed(RuntimeError):
    """A generated shot is missing, undecodable, or frozen."""


def is_quota(message: str) -> bool:
    m = message.lower()
    return ("quota" in m or "gpu task aborted" in m or "exceeded" in m
            or "not enough" in m and "gpu" in m)


def client(space: str = SPACE):
    try:
        from gradio_client import Client
    except ImportError as exc:  # a fresh pod has no gradio_client
        raise SystemExit("need `pip install gradio-client` (requirements.txt): "
                         f"{exc}")
    return Client(space, verbose=False)


def generate(prompt: str, *, height: int, width: int, seconds: float,
             seed: int, space: str = SPACE, attempts: int = 2) -> dict:
    """One shot from the Space. Raises Refused on a quota wall, ShotFailed after
    the last attempt -- a silent empty result is never returned."""
    if max(height, width) > MAX_SIDE:
        raise SystemExit(f"the Space caps a side at {MAX_SIDE}: "
                         f"{width}x{height} is not possible")
    c = client(space)
    last = ""
    for attempt in range(1, attempts + 1):
        t0 = time.time()
        try:
            out = c.predict(
                prompt, NEGATIVE, None, None, height, width, "text-to-video",
                seconds, 9, seed, False, 1, True, api_name="/text_to_video")
        except Exception as exc:  # noqa: BLE001 - the Space's error text is the signal
            msg = str(exc)
            if is_quota(msg):
                raise Refused(f"Space refused (quota): {msg.splitlines()[0][:200]}")
            last = msg
            if attempt < attempts:
                time.sleep(5 * attempt)
                continue
            raise ShotFailed(f"generation failed: {msg.splitlines()[0][:200]}")
        video = out[0]["video"] if isinstance(out, (list, tuple)) else out["video"]
        return {"prompt": prompt, "seed": int(out[1]), "src": video,
                "wall": round(time.time() - t0, 1)}
    raise ShotFailed(last)


def check_shot(shot: dict, floor: float = MOTION_FLOOR) -> dict:
    """A shot must exist, decode, run long enough, and actually move."""
    src = shot.get("src") or ""
    if not os.path.exists(src):
        raise ShotFailed(f"shot file missing: {src!r}")
    info = probe(src)
    if info["frames"] < 2 or info["dur"] < MIN_SECONDS:
        raise ShotFailed(f"shot too short: {info}")
    motion = CS.measure_motion(src)
    if motion["mean"] < floor:
        raise ShotFailed(f"shot is frozen (motion {motion['mean']} < {floor})")
    shot.update(info=info, motion=motion)
    return shot


def normalise_clip(src: str, dst: str, w: int = W, h: int = H,
                   slow: float = 1.0) -> None:
    vf = []
    if slow > 1.01:
        # Scarce shots: stretch the real motion instead of repeating a still.
        vf.append(f"setpts={slow:.3f}*PTS")
        vf.append("minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:"
                  "me_mode=bidir:vsbmc=1")
    vf += [f"scale={w}:{h}:force_original_aspect_ratio=decrease",
           f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2", "setsar=1", f"fps={FPS}"]
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", src,
         "-vf", ",".join(vf),
         "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
         "-color_primaries", "bt709", "-color_trc", "bt709",
         "-colorspace", "bt709", "-an", dst])


def _xfade_pass(clips: list, out: str, fade: float) -> None:
    durs = [probe(c)["dur"] for c in clips]
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for c in clips:
        cmd += ["-i", c]
    filt, prev, offset = [], "[0:v]", 0.0
    for i in range(1, len(clips)):
        offset += durs[i - 1] - fade
        label = f"[x{i}]"
        filt.append(f"{prev}[{i}:v]xfade=transition=fade:duration={fade}"
                    f":offset={offset:.3f}{label}")
        prev = label
    cmd += ["-filter_complex", ";".join(filt), "-map", prev,
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-an", out]
    run(cmd)


def join(clips: list, out: str, fade: float = 0.4, workdir: str | None = None,
         slow: float = 1.0, w: int = W, h: int = H,
         fade_in: float = 0.0, fade_out: float = 0.0) -> str:
    """Crossfade the shots into one file, at most 6 streams per pass (house rule)."""
    if not clips:
        raise ShotFailed("nothing to join")
    workdir = workdir or tempfile.mkdtemp(prefix="genvideo-")
    norm = []
    for i, c in enumerate(clips):
        dst = os.path.join(workdir, f"n{i:02d}.mp4")
        normalise_clip(c, dst, w, h, slow)
        norm.append(dst)
    while len(norm) > 6:
        nxt = []
        for k in range(0, len(norm), 6):
            group = norm[k:k + 6]
            if len(group) == 1:
                nxt.append(group[0])
                continue
            dst = os.path.join(workdir, f"p{len(nxt):02d}.mp4")
            _xfade_pass(group, dst, fade)
            nxt.append(dst)
        norm = nxt
    if len(norm) == 1:
        shutil.copy(norm[0], out)
    else:
        _xfade_pass(norm, out, fade)
    if fade_in > 0 or fade_out > 0:
        dur = probe(out)["dur"]
        vf = []
        if fade_in > 0:
            vf.append(f"fade=t=in:st=0:d={fade_in}")
        if fade_out > 0:
            vf.append(f"fade=t=out:st={max(0.0, dur - fade_out):.3f}:d={fade_out}")
        tmp = out + ".fade.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", out, "-vf", ",".join(vf),
             "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
             "-color_primaries", "bt709", "-color_trc", "bt709",
             "-colorspace", "bt709", "-an", tmp])
        os.replace(tmp, out)
    return out


def bed(audio: str, seconds: float, out: str, fade_in: float = 0.5,
        fade_out: float = 1.0) -> str:
    """Loop the bed to the picture's length (loudness is `mux_guarded`'s job)."""
    af = [f"afade=t=in:st=0:d={fade_in}"]
    if fade_out > 0:
        af.append(f"afade=t=out:st={max(0.0, seconds - fade_out):.3f}:d={fade_out}")
    run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1",
         "-i", audio, "-t", f"{seconds:.3f}", "-af", ",".join(af), "-ar", "48000",
         "-c:a", "pcm_s16le", out])
    return out


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description="text-to-video from a free HF Space")
    ap.add_argument("--prompt", action="append", default=[],
                    help="one shot per prompt (repeatable)")
    ap.add_argument("--prompts-file", help="one prompt per line, # comments")
    ap.add_argument("--seconds", type=float, default=3.0, help="per shot")
    ap.add_argument("--height", type=int, default=H)
    ap.add_argument("--width", type=int, default=W)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--fade", type=float, default=0.4)
    ap.add_argument("--fade-in", type=float, default=0.0,
                    help="fade up from black (seconds)")
    ap.add_argument("--fade-out", type=float, default=0.0,
                    help="fade down to black (seconds)")
    ap.add_argument("--slow", type=float, default=1.0,
                    help="stretch each shot by this factor (motion-interpolated) "
                         "-- screen time from scarce quota")
    ap.add_argument("--size", default=f"{W}x{H}", help="output frame, WxH")
    ap.add_argument("--audio", help="music bed (mp3/wav); pinned to -14 LUFS")
    ap.add_argument("--motion-floor", type=float, default=MOTION_FLOOR)
    ap.add_argument("--space", default=SPACE)
    ap.add_argument("--keep-shots", help="directory that keeps the raw shots")
    ap.add_argument("--from-shots", help="join saved shots (shot*.mp4) instead of "
                                        "asking the Space -- the way to finish a run "
                                        "after the quota wall")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    kill_switch.require_running()

    prompts = list(args.prompt)
    if args.prompts_file:
        with open(args.prompts_file, encoding="utf-8") as fh:
            prompts += [ln.strip() for ln in fh
                        if ln.strip() and not ln.lstrip().startswith("#")]
    if not prompts and not args.from_shots:
        ap.error("need at least one --prompt or a --prompts-file")

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    shots_dir = args.keep_shots or tempfile.mkdtemp(prefix="genvideo-shots-")
    os.makedirs(shots_dir, exist_ok=True)

    made = []
    try:
        if args.from_shots:
            files = sorted(glob.glob(os.path.join(args.from_shots, "*.mp4")))
            if not files:
                raise ShotFailed(f"no *.mp4 in {args.from_shots}")
            for i, path in enumerate(files):
                shot = {"prompt": prompts[i] if i < len(prompts) else None,
                        "seed": None, "src": path, "wall": 0.0,
                        "sha256": sha256(path)}
                check_shot(shot, args.motion_floor)
                print(f"  shot {i}: saved {shot['info']['w']}x{shot['info']['h']} "
                      f"{shot['info']['dur']:.2f}s motion {shot['motion']['mean']}")
                made.append(shot)
        else:
            for i, prompt in enumerate(prompts):
                shot = generate(prompt, height=args.height, width=args.width,
                                seconds=args.seconds, seed=args.seed + i,
                                space=args.space)
                dst = os.path.join(shots_dir, f"shot{i:02d}.mp4")
                shutil.copy(shot["src"], dst)
                shot["src"] = dst
                check_shot(shot, args.motion_floor)
                shot["sha256"] = sha256(dst)
                print(f"  shot {i}: {shot['info']['w']}x{shot['info']['h']} "
                      f"{shot['info']['dur']:.2f}s motion {shot['motion']['mean']} "
                      f"seed {shot['seed']} wall {shot['wall']}s")
                made.append(shot)
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        print("no file written -- the free ZeroGPU allowance is per IP; retry "
              "later, or finish a run from its saved shots with --from-shots",
              file=sys.stderr)
        return EXIT_REFUSED
    except ShotFailed as exc:
        print(f"SHOT FAILED after {len(made)}: {exc}", file=sys.stderr)
        return EXIT_SHOT

    if not args.from_shots and len(made) != len(prompts):
        print(f"partial set ({len(made)}/{len(prompts)}) -- refusing", file=sys.stderr)
        return EXIT_SHOT

    try:
        ow, oh = (int(x) for x in args.size.lower().split("x"))
        silent = args.out + ".v.mp4" if args.audio else args.out
        join([s["src"] for s in made], silent, args.fade,
             slow=args.slow, w=ow, h=oh,
             fade_in=args.fade_in, fade_out=args.fade_out)
        info = probe(silent)
        if args.audio:
            work = tempfile.mkdtemp(prefix="genvideo-mux-")
            try:
                wav = bed(args.audio, info["dur"], os.path.join(work, "bed.wav"),
                          fade_out=args.fade_out or 1.0)
                import make_short as MS  # house loudnorm + mux-overshoot loop
                MS.mux_guarded(silent, wav, args.out, work)
            finally:
                shutil.rmtree(work, ignore_errors=True)
                if os.path.exists(silent):
                    os.remove(silent)
            info = probe(args.out)
    except subprocess.CalledProcessError as exc:
        print(f"JOIN FAILED: {(exc.stderr or '')[-400:]}", file=sys.stderr)
        return EXIT_JOIN
    except RuntimeError as exc:
        print(f"MUX FAILED: {exc}", file=sys.stderr)
        return EXIT_JOIN

    meta = {"space": None if args.from_shots else args.space,
            "joined_from_saved": bool(args.from_shots),
            "shots": [{k: s.get(k) for k in
                       ("prompt", "seed", "wall", "info", "motion", "sha256")}
                      for s in made],
        "out": {"path": os.path.abspath(args.out), "sha256": sha256(args.out),
                **info},
        "audio": args.audio, "built": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                   time.gmtime())}
    with open(os.path.splitext(args.out)[0] + ".json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
    print(f"built {args.out}: {info['w']}x{info['h']} {info['dur']:.2f}s "
          f"{len(made)} shots")
    return 0


if __name__ == "__main__":
    sys.exit(main())
