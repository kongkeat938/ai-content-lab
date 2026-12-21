#!/usr/bin/env python3
"""The generative-video rail must build, and must refuse -- both are tested here.

No network: the Space call is stubbed with clips ffmpeg makes locally, so the
guard proves the parts that decide whether a file ships:

  1. a quota answer from the Space is recognised (the exact 2026-12-19 text) and a
     plain error is not;
  2. a shot that does not move is refused, and a missing shot is refused;
  3. three shots join into ONE file at the 9:16 house frame, shorter than the sum
     of the shots because of the crossfades;
  4. a run whose second shot fails writes NO output and exits 5 (a partial set
     never ships);
  5. `content/STOP` stops the rail before it calls the Space at all (exit 3);
  6. a run can finish from saved shots (`--from-shots`) after the quota wall;
  7. `--slow` stretches real motion (screen time from scarce quota) and `--size`
     re-frames the output.

    python3 scripts/test_gen_video_ai.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_video_ai as GV  # noqa: E402

fails = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{(' -- ' + detail) if detail else ''}")
    if not ok:
        fails += 1


def moving_clip(path: str, seconds: float = 1.5, src: str = "testsrc") -> str:
    """A clip whose frames really differ (testsrc scrolls)."""
    subprocess.run(stdin=subprocess.DEVNULL, args=["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                    "-i", f"{src}=s=320x240:r=30", "-t", str(seconds),
                    "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", path],
                   check=True)
    return path


def loudness(path: str) -> tuple:
    """(integrated LUFS, true peak dBFS) measured on the real file."""
    r = subprocess.run(stdin=subprocess.DEVNULL, args=["ffmpeg", "-hide_banner", "-i", path, "-af",
                        "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    i = re.findall(r"I:\s*(-?\d+\.\d+)\s*LUFS", r.stderr)
    tp = re.findall(r"Peak:\s*(-?\d+\.\d+)\s*dBFS", r.stderr)
    return (float(i[-1]) if i else 999.0, float(tp[-1]) if tp else 999.0)


def yavg(path: str, at: str = "first") -> float:
    """Mean luma of the first or last frame -- 0 = black."""
    seek = ["-sseof", "-0.15"] if at == "last" else []
    r = subprocess.run(stdin=subprocess.DEVNULL, args=["ffmpeg", "-hide_banner", *seek, "-i", path, "-vf",
                        "signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                        "-vframes", "1", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"YAVG=([\d.]+)", r.stderr)
    return float(m[-1]) if m else 255.0


def frozen_clip(path: str, seconds: float = 1.5) -> str:
    """One still held for the whole clip -- the shape a stuck model returns."""
    subprocess.run(stdin=subprocess.DEVNULL, args=["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                    "-i", "color=c=navy:s=320x240:r=30", "-t", str(seconds),
                    "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", path],
                   check=True)
    return path


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        # 1. quota detection
        real = ("You have exceeded your ZeroGPU quota (120s requested vs "
                "-60s left). Please try again later")
        check("quota text recognised", GV.is_quota(real))
        check("plain error is not quota",
              not GV.is_quota("HTTP 500 internal server error"))

        # 2. shot verification can fail
        ok_clip = moving_clip(os.path.join(td, "move.mp4"))
        still = frozen_clip(os.path.join(td, "still.mp4"))
        try:
            GV.check_shot({"src": ok_clip})
            check("moving shot accepted", True)
        except GV.ShotFailed as exc:
            check("moving shot accepted", False, str(exc))
        try:
            GV.check_shot({"src": still})
            check("frozen shot refused", False, "it was accepted")
        except GV.ShotFailed:
            check("frozen shot refused", True)
        try:
            GV.check_shot({"src": os.path.join(td, "nope.mp4")})
            check("missing shot refused", False, "it was accepted")
        except GV.ShotFailed:
            check("missing shot refused", True)

        # 3. the join: one file, house frame, crossfades shorten it
        clips = [moving_clip(os.path.join(td, f"j{i}.mp4"), 1.5) for i in range(3)]
        joined = os.path.join(td, "joined.mp4")
        GV.join(clips, joined, fade=0.4)
        info = GV.probe(joined)
        total = sum(GV.probe(c)["dur"] for c in clips)
        check("join is one 720x1280 file",
              (info["w"], info["h"]) == (GV.W, GV.H), f"{info['w']}x{info['h']}")
        check("join length = shots - fades",
              abs(info["dur"] - (total - 2 * 0.4)) < 0.35,
              f"{info['dur']:.2f}s vs {total - 0.8:.2f}s")

        # 4. a failed shot ships nothing
        out = os.path.join(td, "out", "partial.mp4")
        real_generate = GV.generate
        calls = {"n": 0}

        def flaky(prompt, **kw):
            calls["n"] += 1
            if calls["n"] == 2:
                raise GV.ShotFailed("stubbed failure")
            return {"prompt": prompt, "seed": 1, "src": ok_clip, "wall": 0.0}

        GV.generate = flaky
        try:
            code = GV.main(["--prompt", "one", "--prompt", "two", "--out", out])
        finally:
            GV.generate = real_generate
        check("failed shot exits 5", code == GV.EXIT_SHOT, f"exit {code}")
        check("failed shot writes no file", not os.path.exists(out))

        # 5. the kill switch stops it before any generation
        stop = os.path.join(td, "STOP")
        with open(stop, "w", encoding="utf-8") as fh:
            fh.write("test stop\n")
        os.environ[GV.kill_switch.STOP_ENV] = stop
        seen = {"called": False}

        def must_not_run(prompt, **kw):
            seen["called"] = True
            return {"prompt": prompt, "seed": 1, "src": ok_clip, "wall": 0.0}

        GV.generate = must_not_run
        try:
            GV.main(["--prompt", "one", "--out", os.path.join(td, "stopped.mp4")])
            code = 0
        except SystemExit as exc:
            code = exc.code
        finally:
            GV.generate = real_generate
            os.environ.pop(GV.kill_switch.STOP_ENV, None)
        check("STOP exits 3", code == GV.EXIT_STOPPED, f"exit {code}")
        check("STOP never calls the Space", not seen["called"])

        # a real build end to end with a stubbed Space
        out2 = os.path.join(td, "full", "demo.mp4")
        GV.generate = lambda p, **kw: {"prompt": p, "seed": 7, "src": ok_clip,
                                       "wall": 0.0}
        try:
            code = GV.main(["--prompt", "a", "--prompt", "b", "--out", out2])
        finally:
            GV.generate = real_generate
        check("stubbed build exits 0", code == 0, f"exit {code}")
        check("stubbed build wrote a file", os.path.exists(out2))
        meta_path = os.path.splitext(out2)[0] + ".json"
        meta = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else {}
        check("metadata records every shot", len(meta.get("shots", [])) == 2,
              f"{len(meta.get('shots', []))} shots")
        check("metadata carries the output sha256",
              len(meta.get("out", {}).get("sha256", "")) == 64)

        # 7. slow motion + resize
        out4 = os.path.join(td, "slow", "s.mp4")
        GV.generate = lambda p, **kw: {"prompt": p, "seed": 7, "src": ok_clip,
                                       "wall": 0.0}
        try:
            code = GV.main(["--prompt", "a", "--prompt", "b", "--out", out4,
                            "--slow", "2", "--size", "540x960"])
        finally:
            GV.generate = real_generate
        info4 = GV.probe(out4) if os.path.exists(out4) else {"w": 0, "h": 0, "dur": 0}
        check("slow build doubles the length",
              abs(info4["dur"] - (2 * 1.5 * 2 - 0.8)) < 0.45,
              f"{info4['dur']:.2f}s vs 5.20s")
        check("slow build honours --size",
              (info4["w"], info4["h"]) == (540, 960), f"{info4['w']}x{info4['h']}")

        # 7b. fades: the piece must open from black and close into black
        out6 = os.path.join(td, "fade", "f.mp4")
        GV.generate = lambda p, **kw: {"prompt": p, "seed": 7, "src": ok_clip,
                                       "wall": 0.0}
        try:
            code = GV.main(["--prompt", "a", "--prompt", "b", "--out", out6,
                            "--fade-in", "0.8", "--fade-out", "0.8"])
        finally:
            GV.generate = real_generate
        head = yavg(out6, "first") if os.path.exists(out6) else 255.0
        tail = yavg(out6, "last") if os.path.exists(out6) else 255.0
        check("fade build exits 0", code == 0, f"exit {code}")
        check("opens from black", head < 30, f"YAVG {head:.1f}")
        check("closes into black", tail < 30, f"YAVG {tail:.1f}")

        # 6. finish a run from saved shots -- no Space call at all
        saved = os.path.join(td, "saved")
        os.makedirs(saved)
        for i in range(2):
            shutil.copy(moving_clip(os.path.join(td, f"s{i}.mp4"), 1.5),
                        os.path.join(saved, f"shot{i:02d}.mp4"))
        out3 = os.path.join(td, "saved_out", "s.mp4")
        GV.generate = must_not_run
        try:
            code = GV.main(["--from-shots", saved, "--out", out3])
        finally:
            GV.generate = real_generate
        check("saved-shot run exits 0", code == 0, f"exit {code}")
        check("saved-shot run joins both files",
              os.path.exists(out3) and abs(GV.probe(out3)["dur"] - 2.6) < 0.4,
              f"{GV.probe(out3)['dur']:.2f}s" if os.path.exists(out3) else "no file")
        meta3 = os.path.join(os.path.dirname(out3), "s.json")
        saved_meta = json.load(open(meta3, encoding="utf-8")) if os.path.exists(meta3) else {}
        check("saved-shot metadata says so",
              saved_meta.get("joined_from_saved") is True)

        # 8. the bed is pinned to the house loudness and the MUXED true peak
        #    clears -3.0 dBFS (AAC overshoot is real: a WAV-only ceiling lost it)
        bed_wav = os.path.join(td, "bed.wav")
        subprocess.run(stdin=subprocess.DEVNULL, args=["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", "sine=frequency=220:sample_rate=48000:duration=8",
                        "-c:a", "pcm_s16le", bed_wav], check=True)
        out5 = os.path.join(td, "aud", "a.mp4")
        GV.generate = lambda p, **kw: {"prompt": p, "seed": 7, "src": ok_clip,
                                       "wall": 0.0}
        try:
            code = GV.main(["--prompt", "a", "--prompt", "b", "--out", out5,
                            "--audio", bed_wav])
        finally:
            GV.generate = real_generate
        i, tp = loudness(out5) if os.path.exists(out5) else (999.0, 999.0)
        check("bed build exits 0", code == 0, f"exit {code}")
        check("bed at the house loudness", abs(i + 14.0) < 1.0, f"{i} LUFS")
        check("muxed true peak clears -3.0 dBFS", tp <= -3.0, f"{tp} dBFS")
        has_a = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
             "stream=codec_name", "-of", "csv=p=0", out5],
            capture_output=True, text=True, stdin=subprocess.DEVNULL
        ).stdout.strip() if os.path.exists(out5) else ""
        check("audio stream present", has_a == "aac", has_a or "none")

    print(f"\n{'FAILED' if fails else 'PASSED'} ({fails} failures)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
