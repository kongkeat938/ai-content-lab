#!/usr/bin/env python3
"""Every threshold in av_audit is locked against a file that measures it.

The numbers come from published standards, and each test builds the failure that standard
describes, measures it, and requires the verdict:

  * narrowband telephone audio (ITU-T wideband speech ends at 7 kHz) -> refused
  * mains hum (a narrow 50 Hz tone over its neighbours)             -> refused
  * a bass note a semitone above the mains (B1, 61.74 Hz + 123.5 Hz) -> NOT hum
  * clipped waveform (flat tops, not transients)                    -> refused
  * a quiet master (YouTube only turns down, never boosts)          -> refused
  * true peak over the EBU R 128 ceiling                            -> refused
  * a still frame (freeze, no motion)                               -> refused
  * a clean, moving, full-band, -14 LUFS work                       -> passes
  * a missing file                                                  -> BLIND, never a pass

Run: python3 scripts/test_av_audit.py   (needs ffmpeg/ffprobe)
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import av_audit  # noqa: E402


def ff(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True,
                   capture_output=True, stdin=subprocess.DEVNULL)


def speech_like(path: str, extra: str = "", seconds: float = 6.0) -> None:
    """A voice-like signal: three formant tones plus broadband breath noise.

    Pink noise was the obvious fixture and it was wrong twice: its 1/f tilt below 200 Hz
    reads as hum, and its smooth spectrum hides a band edge. Tones at 220/660/1320 Hz with
    a noise floor behave like a voice for every measurement here.
    """
    expr = ("0.30*sin(2*PI*220*t)+0.15*sin(2*PI*660*t)+0.08*sin(2*PI*1320*t)+0.06*(random(0)-0.5)"
            "|0.30*sin(2*PI*220*t)+0.15*sin(2*PI*660*t)+0.08*sin(2*PI*1320*t)+0.06*(random(1)-0.5)")
    chain = "highpass=f=150,loudnorm=I=-14:TP=-2:LRA=9"
    if extra:
        chain += "," + extra
    ff(["-f", "lavfi", "-i", f"aevalsrc={expr}:d={seconds}:s=48000",
        "-af", chain, "-ac", "2", "-c:a", "pcm_s16le", path])


def moving_video(path: str, audio: str | None = None, seconds: float = 6.0) -> None:
    """A moving picture made of real art, not a test pattern.

    testsrc2 has hard 16-px structure of its own, so the block-edge detector read it as
    "compression blocks" (5.37 against a 1.25 ceiling) and a passing clip was refused --
    a fixture that is not a work cannot test a work (2026-11-30).
    """
    import gen_cover_image as G
    art = os.path.join(os.path.dirname(path), "art_fixture.jpg")
    with open(art, "wb") as fh:
        fh.write(G.from_procedural(7, "dharma", 720, 1280))
    frames = max(2, int(seconds * 10))
    args = ["-loop", "1", "-i", art]
    if audio:
        args += ["-i", audio]
    args += ["-t", f"{seconds}", "-vf",
             f"zoompan=z='min(1+0.15*on/{frames},1.2)':d=1:s=720x1280:fps=10,"
             "scale=640:360,format=yuv420p"]
    if audio:
        args += ["-c:a", "aac", "-ar", "48000", "-ac", "2"]
    args += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path]
    ff(args)


def main() -> int:
    fails: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        def p(name: str) -> str:
            return os.path.join(tmp, name)

        speech_like(p("clean.wav"))
        speech_like(p("telephone.wav"), "lowpass=f=3400,lowpass=f=3400,lowpass=f=3400,lowpass=f=3400")
        # mains hum is a harmonic series (50/100/150 Hz), not a single sine
        ff(["-f", "lavfi", "-i", "sine=f=50:d=6:r=48000", "-f", "lavfi",
            "-i", "sine=f=100:d=6:r=48000", "-f", "lavfi", "-i", "sine=f=150:d=6:r=48000",
            "-i", p("clean.wav"),
            "-filter_complex",
            "[0]volume=0.05[a];[1]volume=0.025[b];[2]volume=0.012[c];"
            "[a][b][c]amix=inputs=3[h];[h][3]amix=inputs=2:duration=first",
            "-ac", "2", "-c:a", "pcm_s16le", p("hum.wav")])
        # A musical bass note is a harmonic series too, and B1 sits 1.7 Hz above the
        # 60 Hz mains. Measured 2026-12-15: a finished 90-minute build was refused for
        # "mains hum 30.9 dB" that was this note in its bed; a fresh render could not
        # have fixed it, so the band has to be the mains line, not +/-3 Hz around it.
        # The carrier is high-passed so the note really stands over its neighbours; a
        # speech bed with its own low noise would hide it and prove nothing.
        ff(["-f", "lavfi", "-i", "sine=f=61.74:d=6:r=48000", "-f", "lavfi",
            "-i", "sine=f=123.48:d=6:r=48000", "-i", p("clean.wav"),
            "-filter_complex",
            "[2]highpass=f=200[car];[0]volume=0.06[a];[1]volume=0.03[b];"
            "[a][b]amix=inputs=2[hh];[hh][car]amix=inputs=2:duration=first:normalize=0",
            "-ac", "2", "-c:a", "pcm_s16le", p("bassnote.wav")])
        # 49.6 Hz + 99.2 Hz: a musical pair 0.4 Hz under the mains, with the same
        # fundamental-plus-second-harmonic shape as hum. The 5 s window resolves 0.2 Hz, so
        # this is measurably not the 50.00 Hz line; a +/-0.5 Hz band called it hum and
        # refused a finished 4K master (2026-12-21).
        ff(["-f", "lavfi", "-i", "sine=f=49.6:d=6:r=48000", "-f", "lavfi",
            "-i", "sine=f=99.2:d=6:r=48000", "-i", p("clean.wav"),
            "-filter_complex",
            "[2]highpass=f=200[car];[0]volume=0.06[a];[1]volume=0.03[b];"
            "[a][b]amix=inputs=2[hh];[hh][car]amix=inputs=2:duration=first:normalize=0",
            "-ac", "2", "-c:a", "pcm_s16le", p("offmains.wav")])
        ff(["-i", p("clean.wav"), "-af", "volume=60", "-c:a", "pcm_s16le", p("clip.wav")])
        ff(["-i", p("clean.wav"), "-af", "volume=0.03", "-c:a", "pcm_s16le", p("quiet.wav")])
        ff(["-i", p("clean.wav"), "-af", "volume=12,alimiter=limit=1.0:level=disabled",
            "-c:a", "pcm_s16le", p("hot.wav")])

        moving_video(p("moving.mp4"), p("clean.wav"))
        ff(["-f", "lavfi", "-i", "color=c=0x224466:s=640x360:d=6:r=10",
            "-i", p("clean.wav"), "-c:a", "aac", "-shortest",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", p("still.mp4")])

        cases = [
            ("telephone.wav", False, "telephone", False),
            ("hum.wav", False, "hum", False),
            ("bassnote.wav", False, None, True),
            ("offmains.wav", False, None, True),
            ("clip.wav", False, "clipped", False),
            ("quiet.wav", False, "LUFS", False),
            ("hot.wav", False, "dBTP", False),
            ("still.mp4", True, "moving", False),
            ("moving.mp4", True, None, True),
            ("clean.wav", False, None, True),
        ]
        for name, with_video, needle, should_pass in cases:
            res = av_audit.audit(p(name), with_video=with_video)
            text = " ".join(res["problems"])
            if should_pass and res["verdict"] != "PASS":
                fails.append(f"{name} should pass but was refused: {text}")
            elif not should_pass and res["verdict"] == "PASS":
                fails.append(f"{name} passed and should not have ({needle})")
            elif not should_pass and needle and needle.lower() not in text.lower():
                fails.append(f"{name} was refused for the wrong reason ({needle}): {text}")
            else:
                print(f"  ok   {name}: {res['verdict']} {text[:110]}")

        blind = av_audit.audit(p("missing.mp4"))
        if blind["verdict"] != "BLIND":
            fails.append(f"a missing file must be BLIND, got {blind['verdict']}")
        else:
            print("  ok   a missing file is BLIND, never a pass")

        # the thresholds themselves are the standards' numbers
        if av_audit.MAX_TRUE_PEAK != -1.0 or av_audit.TARGET_LUFS != -14.0:
            fails.append("the R 128 / platform targets were changed")

    if fails:
        print("FAIL test_av_audit.py :: " + "; ".join(fails))
        return 1
    print("OK: hum, clipping, quiet, band edge, freeze and true peak are measured and refused")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
