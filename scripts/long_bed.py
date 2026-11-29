#!/usr/bin/env python3
"""Build one long, non-repeating bed out of short Flow Music songs.

Flow Music tops out at ~3 minutes per song (measured 2026-11-29: an 8-minute prompt came
back at 2:58 and a 20-minute prompt answered "Generate the 3-minute base"), so a 2-hour
sleep video that loops one song would repeat it ~40 times. Chaining ~20 songs with a
crossfade gives a 60-minute bed that only repeats twice -- and the joins are inaudible
because each song is faded into the next, not cut.

    python3 scripts/long_bed.py --minutes 60 --out assets/music/bed-long-sleep-60.mp3
    python3 scripts/long_bed.py --minutes 60 --generate      # make songs until it fits

Every source and the finished bed must measure as music (test_music_beds); a short
source or a non-music bed exits non-zero instead of writing a half bed.
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MUSIC = os.path.join(ROOT, "assets", "music")

# Rotating moods so a long bed does not sound like one idea repeated. Each entry is a
# Flow Music prompt; the take lands as assets/music/bed-flow-gen<NN>.mp3.
PROMPTS = [
    "instrumental only, no vocals, 3 minutes, warm felt piano over soft steady rain, very slow 55 BPM, no drums, sleepy",
    "instrumental only, no vocals, 3 minutes, Thai temple night, bamboo flute and low warm drone, distant crickets, no drums",
    "instrumental only, no vocals, 3 minutes, gentle koto and warm analog pad, spacious, no drums, meditative",
    "instrumental only, no vocals, 3 minutes, soft string pad with slow heartbeat pulse, deep calm, no drums",
    "instrumental only, no vocals, 3 minutes, music box melody over warm tape hiss, dreamy, very slow",
    "instrumental only, no vocals, 3 minutes, low harmonium drone with soft temple bell, dharma meditation, spacious",
    "instrumental only, no vocals, 3 minutes, ocean waves and slow marimba, peaceful night, no drums",
    "instrumental only, no vocals, 3 minutes, warm analog synth pad, extremely slow evolution, no melody, no drums",
    "instrumental only, no vocals, 3 minutes, soft cello and rain on a window, melancholic calm, no drums",
    "instrumental only, no vocals, 3 minutes, night forest ambience with soft wind and low pad, no drums",
    "instrumental only, no vocals, 3 minutes, slow piano with reverb tail and distant thunder, sleepy",
    "instrumental only, no vocals, 3 minutes, Thai pin flute with soft drone and water sounds, calm",
]


def load_measure():
    spec = importlib.util.spec_from_file_location("tmb", os.path.join(HERE, "test_music_beds.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.measure


def ffbin():
    # static_ffmpeg is a pod convenience; CI installs ffmpeg with apt and has no
    # static_ffmpeg package, so a missing import must fall through to PATH ffmpeg.
    saved = list(sys.path)
    sys.path[:] = [q for q in sys.path if os.path.abspath(q or ".") != HERE]
    try:
        import static_ffmpeg
        static_ffmpeg.add_paths()
    except ImportError:
        pass
    finally:
        sys.path[:] = saved


def duration(path: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True, check=True,
                       stdin=subprocess.DEVNULL)
    return float(r.stdout.strip())


def sources(out: str) -> list[str]:
    files = [p for p in sorted(glob.glob(os.path.join(MUSIC, "bed-flow-*.mp3")))
             if os.path.abspath(p) != os.path.abspath(out)]
    return files


def generate(n: int) -> bool:
    """One more song via flow_music.py. False when the generator refuses."""
    name = f"gen{n:02d}"
    dst = os.path.join(MUSIC, f"bed-flow-{name}.mp3")
    if os.path.exists(dst):
        return True
    prompt = PROMPTS[(n - 1) % len(PROMPTS)]
    r = subprocess.run([sys.executable, os.path.join(HERE, "flow_music.py"),
                        "--bed", "--name", name, prompt], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    print(f"  gen{n:02d}: rc={r.returncode} {r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[-120:]}",
          flush=True)
    return r.returncode == 0 and os.path.exists(dst)


def chain(files: list[str], out_wav: str, fade: float) -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for f in files:
        cmd += ["-i", f]
    parts, prev = [], "0:a"
    for i in range(1, len(files)):
        label = f"a{i}"
        parts.append(f"[{prev}][{i}:a]acrossfade=d={fade}:c1=tri:c2=tri[{label}]")
        prev = label
    graph = ";".join(parts) + f";[{prev}]aresample=48000[out]"
    cmd += ["-filter_complex", graph, "-map", "[out]", "-ac", "2", "-ar", "48000", out_wav]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fade", type=float, default=6.0, help="crossfade seconds")
    ap.add_argument("--generate", action="store_true",
                    help="make more songs with flow_music.py until the source is long enough")
    ap.add_argument("--max-songs", type=int, default=40)
    a = ap.parse_args()
    ffbin()
    measure = load_measure()
    target = a.minutes * 60.0

    files = sources(a.out)
    if not files:
        print("FAIL: no bed-flow-*.mp3 source songs -- run flow_music.py first")
        return 2
    total = sum(duration(f) for f in files) - a.fade * (len(files) - 1)

    n = len(glob.glob(os.path.join(MUSIC, "bed-flow-gen*.mp3")))
    while a.generate and total < target and len(files) < a.max_songs:
        n += 1
        if not generate(n):
            print("FAIL: the generator could not add a song -- stopping rather than looping one")
            return 3
        files = sources(a.out)
        total = sum(duration(f) for f in files) - a.fade * (len(files) - 1)
        print(f"source: {len(files)} songs, {total / 60:.1f} min of {a.minutes:.0f} min", flush=True)

    if total < target:
        print(f"FAIL: source is {total / 60:.1f} min, need {a.minutes:.0f} min"
              f"{' (use --generate)' if not a.generate else ''}")
        return 4

    bad = [f for f in files if not measure(f)["is_music"]]
    if bad:
        print(f"FAIL: not music: {[os.path.basename(b) for b in bad]}")
        return 5

    work = "/tmp/_longbed"
    os.makedirs(work, exist_ok=True)
    chain(files, os.path.join(work, "chain.wav"), a.fade)

    spec = importlib.util.spec_from_file_location("ma", os.path.join(HERE, "make_audio.py"))
    ma = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ma)
    ma.loudnorm2(os.path.join(work, "chain.wav"), os.path.join(work, "norm.wav"))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(work, "norm.wav"),
                    "-c:a", "libmp3lame", "-b:a", "192k", a.out], check=True,
                   stdin=subprocess.DEVNULL)

    got = duration(a.out)
    lufs, tp = ma.measure(a.out)
    m = measure(a.out)
    print(f"bed: {os.path.relpath(a.out, ROOT)} {got / 60:.1f} min from {len(files)} songs "
          f"| {lufs} LUFS, TP {tp} dBFS | {m}")
    if not m["is_music"]:
        os.remove(a.out)
        print("FAIL: the joined bed does not measure as music")
        return 6
    if got < target * 0.98:
        print(f"FAIL: {got / 60:.1f} min is short of {a.minutes:.0f} min")
        return 7
    return 0


if __name__ == "__main__":
    sys.exit(main())
