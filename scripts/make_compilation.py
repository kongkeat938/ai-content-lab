"""Build a long sleep compilation from several short narrated pieces.

The channels ship 10-12 minute episodes, but the winning format in the
dharma-before-sleep niche is a 90-180 minute file that a listener leaves playing
all night (measured: the top clips in the niche are 82-240 minutes). This is that
format: it stitches short pieces into one continuous track and lays a slow
ambient bed underneath the whole thing.

The join is deliberate — a compilation is not a playlist. Each piece is mastered
on its own, then the parts are concatenated with a few seconds of silence between
them, so the listener hears a pause for a breath rather than a cut.

Everything here is free: edge-tts for the voice, ffmpeg for the mix. The bed is
real instrumental music drawn from assets/music (the owner forbade the
synthesised drone); when none is available the voice ships clean.

Usage:
    python make_compilation.py --out work/night/compilation.mp3 \
        --part scripts/night/*.txt --work work/night
"""
import argparse
import glob
import importlib.util
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import make_audio  # noqa: E402


def music_beds() -> list[str]:
    d = os.path.join(ROOT, "assets", "music")
    if not os.path.isdir(d):
        return []
    return sorted(os.path.join(d, f) for f in os.listdir(d)
                  if f.lower().endswith((".mp3", ".wav", ".m4a", ".ogg")))


def is_music(path: str) -> bool:
    """True when the bed passes the committed music test (not a sine drone)."""
    try:
        spec = importlib.util.spec_from_file_location(
            "_tmb", os.path.join(HERE, "test_music_beds.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return bool(mod.measure(path)["is_music"])
    except Exception:  # noqa: BLE001 - never let a measurement fault mute the file
        return False

# How far the bed sits below the voice. Measured on the reference clip: a bed
# 6-20 dB under the voice reads as "there is music" without ever fighting the
# narration. A sleep bed sits at the quiet end of that band.
BED_UNDER_VOICE_DB = 16.0
VOICE = "th-TH-NiwatNeural"
RATE, PITCH = "-12%", "-10Hz"
PAUSE_BETWEEN = 3.5  # seconds of silence inside a piece, between its lines
# Every piece also ends with its pad, so the join between two pieces was 4.5-4.7 s of silence
# (measured 2026-12-28 with `audio_flow_guard.py`). In a quiet bedtime track that hole sounds
# like the file has ended, and it landed exactly where the retention curve falls. One breath,
# not a gap: the join keeps a short tail and the music bed carries across it.
PART_TAIL = 0.5
# edge-tts pauses ~1.1 s per newline, and the night scripts are written one clause per line,
# so a piece became a metronome: a second of speech, a second of dead air, for ninety minutes.
# Measured 2026-12-28: 25-line piece = 66% speech with a 1 s hole every 2 s, and the channel's
# retention curve falls 61-83 points between minute 1 and minute 2 on every long-form. Merging
# the short lines took the same piece to 81% speech and halved the holes.
MERGE_CHARS = 110


def flow_lines(text: str, min_chars: int = MERGE_CHARS) -> str:
    """Join a clause-per-line script into paragraphs, so the voice breathes instead of ticking."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    out, buf = [], ""
    for ln in lines:
        buf = f"{buf} {ln}".strip() if buf else ln
        if len(buf) >= min_chars:
            out.append(buf)
            buf = ""
    if buf:
        out.append(buf)
    return "\n".join(out) + "\n"



def run(cmd: list, **kw) -> None:
    subprocess.run(cmd, check=True, capture_output=True, **kw)


def duration(path: str) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def narrator_for(base: str) -> str | None:
    """Which voice a piece wants, from a marker in its filename.

    A compilation can mix narrators: a piece named `09_metta.edge.txt` is spoken
    in the house voice while its neighbours keep K's tone. The marker is the final
    dot-separated tag (after the name); anything else is `None`, meaning "whatever
    the environment says".
    """
    tags = base.split(".")
    if len(tags) >= 2 and tags[-1] in ("edge", "fish", "openvoice"):
        return tags[-1]
    return None


def build_part(script: str, work: str, voice: str = VOICE,
               want_timing: bool = False, merge: bool = True) -> dict:
    """Synthesise and master one piece. Resumable: an existing part is reused."""
    base = os.path.splitext(os.path.basename(script))[0]
    out = os.path.join(work, f"part_{base}.mp3")
    meta = os.path.join(work, f"part_{base}.json")
    timing = os.path.join(work, f"part_{base}.timing.json")
    if os.path.exists(out) and os.path.exists(meta):
        info = json.load(open(meta, encoding="utf-8"))
        if info.get("duration_sec", 0) > 30 and (not want_timing or os.path.exists(timing)):
            print(f"  {base}: cached ({info['duration_sec']:.0f}s)")
            return info
    narrator = narrator_for(base)
    if merge:
        text = open(script, encoding="utf-8").read()
        flowed = flow_lines(text)
        if flowed != text:
            script = os.path.join(work, f"flow_{base}.txt")
            open(script, "w", encoding="utf-8").write(flowed)
    if want_timing:
        # build_with_timing speaks through edge-tts directly to capture boundary
        # events, so it cannot honour a non-edge narrator; the kinetic caption
        # track is only correct when the piece is edge-voiced (the default).
        info = make_audio.build_with_timing(script, out, voice, RATE, PITCH,
                                            PART_TAIL, timing)
    else:
        info = make_audio.build(script, out, voice, RATE, PITCH, PART_TAIL,
                                narrator=narrator)
    info["name"] = base
    info["narrator"] = narrator or os.environ.get("NARRATOR", "auto")
    # The provider that actually spoke, not the one that was asked for: a build log
    # that only says "auto" cannot tell a cloned voice from a robotic fallback.
    info["provider"] = getattr(make_audio, "LAST_PROVIDER", "")
    json.dump(info, open(meta, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"  {base}: {info['duration_sec']:.0f}s  {info['lufs']} LUFS  "
          f"[{info['narrator']}]")
    return info


def decoded_seconds(path: str) -> float:
    """Decoded length in seconds -- what `concat` actually stitches.

    An MP3's *container* duration includes frame padding: measured 2026-11-16, a
    10.000 s tone reports 10.031 s. `concat` decodes to PCM, so summing container
    durations drifts ~31 ms per part (a second over a long file), which would
    slide every caption later. Decoding to raw PCM and counting samples is exact.
    """
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "s16le",
         "-ac", "2", "-ar", "48000", "-"], capture_output=True)
    return len(p.stdout) / (4 * 48000)


def merge_timing(part_files: list, work: str, total: float, out: str) -> int:
    """Fold each part's line starts into one timeline for the final audio.

    The kinetic renderer needs every caption's start on the *stitched* track, so
    a part's line times are shifted by the summed decoded duration of the parts
    before it. Repeated pieces (the loop to reach `--minutes`) are handled
    naturally because the caller passes the final file order, not the unique set.
    """
    lines, offset = [], 0.0
    for pf in part_files:
        base = os.path.splitext(os.path.basename(pf))[0]
        if base.startswith("part_"):
            base = base[len("part_"):]
        tp = os.path.join(work, f"part_{base}.timing.json")
        if os.path.exists(tp):
            for ln in json.load(open(tp, encoding="utf-8")).get("lines", []):
                if ln.get("start") is not None and (ln.get("text") or "").strip():
                    lines.append({"text": ln["text"],
                                  "start": round(ln["start"] + offset, 3)})
        offset += decoded_seconds(pf)
    json.dump({"duration_sec": round(total, 3), "lines": lines},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return len(lines)


def concat(parts: list, out: str) -> None:
    listfile = out + ".list.txt"
    with open(listfile, "w", encoding="utf-8") as f:
        for p in parts:
            f.write(f"file '{os.path.abspath(p)}'\n")
    # Re-encode to one PCM stream: MP3 frame padding would otherwise put a tiny
    # gap at every join.
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", listfile, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", out])
    os.remove(listfile)


def hook_piece(text: str, work: str, voice: str = VOICE,
               want_timing: bool = False) -> dict | None:
    """Synthesise a short opening hook and return its info, or None if empty.

    The advisor panel (2026-11-07) put this first: people leave in the first
    minute, so the file must state its promise before it settles in. The hook is
    spoken once, in front of the looped body, so a replay passes through it again
    -- which is correct, the promise is what earns the next minute.
    """
    text = (text or "").strip()
    if not text:
        return None
    path = os.path.join(work, "00_hook.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    info = build_part(path, work, voice, want_timing=want_timing)
    info["name"] = "00_hook"
    return info


AUDIO_PEAK_MAX = -3.3


def sequence_to_length(parts: list, target_seconds: float) -> tuple:
    """The narration plays once; length is made up with the music bed.

    Measured 2026-12-16: every long-form release repeated its pieces 5-9 times
    (receipt `cycles`), and average view duration never reached one cycle (AVD
    88-774 s against cycles of 620-1978 s), so the repeats bought no watch time
    while costing 7.7x the render. YouTube's monetization policy also bars
    content that "looks like it's made with a template" and asks that "the
    substance of each video be materially varied", which a rotated repeat of the
    same pieces is not. The bed is extended instead -- see `plan_lengths`.

    Returns (file list, cycles); cycles is always 1 now.
    """
    return list(parts), 1


def plan_lengths(narration_sec: float, target_sec: float) -> float:
    """Bed length for one narration pass: the longer of the two."""
    return max(narration_sec, target_sec)



def bed_for(seconds: float, work: str, seed_file: str | None = None,
            key: str | None = None, ledger: str | None = None) -> str | None:
    """A real instrumental bed, looped to the length of the voice track.

    The synthesised drone that used to stand here is gone. Measured 2026-11-09 it
    fails the music test (tone_share 0.196, partials 5, env 0.34 -- one held low
    tone) and the owner forbade that "hum". `seed_file` is the owner's own music;
    otherwise a validator-passing bed is drawn from assets/music, and the `ledger`
    records which build used which bed so two videos do not share one. When none
    is available the caller is told to leave the voice clean, never to hum.
    """
    if seed_file:
        if not os.path.exists(seed_file):
            raise SystemExit(f"bed file not found: {seed_file}")
        seed = seed_file
    else:
        pool = [p for p in music_beds() if is_music(p)]
        if not pool:
            return None
        seed = _pick_unique_bed(pool, key, ledger)
    out = os.path.join(work, "bed.wav")
    run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", seed,
         "-t", f"{seconds:.3f}", "-ar", "48000", "-ac", "2",
         "-c:a", "pcm_s16le", out])
    return out


def _pick_unique_bed(pool: list[str], key: str | None, ledger: str | None) -> str:
    """Pick a bed no other build has used yet, when a ledger and key are given."""
    used: dict = {}
    if ledger and os.path.exists(ledger):
        try:
            with open(ledger, encoding="utf-8") as fh:
                used = json.load(fh).get("beds", {})
        except (OSError, ValueError):
            used = {}
    if key:
        free = [p for p in pool if used.get(os.path.basename(p), key) == key]
        pick = free[0] if free else pool[hash(key) % len(pool)]
        if ledger:
            used[os.path.basename(pick)] = key
            tmp = ledger + ".part"
            os.makedirs(os.path.dirname(os.path.abspath(ledger)), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"beds": used}, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, ledger)
        return pick
    return random.choice(pool)


# The bed carries the low end the voice chain already cut at 85 Hz, so a 49.6 Hz
# mains hum in a bed is the only way it reaches the master -- measured 2026-12-27
# (`ch1_auto_202651_g163`: 13.5 dB above its neighbours, reviewer refused). The
# bed is high-passed at 80 Hz: still musical bass, no mains.
BED_HIGHPASS = 80


def mix(voice: str, bed: str, out: str,
        headroom_db: float = BED_UNDER_VOICE_DB) -> None:
    v_lufs, _ = make_audio.measure(voice)
    b_lufs, _ = make_audio.measure(bed)
    if "?" in (v_lufs, b_lufs):
        raise RuntimeError(f"could not measure levels (voice={v_lufs} bed={b_lufs})")
    target_bed = float(v_lufs) - headroom_db
    gain = target_bed - float(b_lufs)
    bed_chain = (f"highpass=f={BED_HIGHPASS}:poles=2,"
                 f"highpass=f={BED_HIGHPASS}:poles=2," if BED_HIGHPASS else "")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", voice, "-i", bed,
         "-filter_complex",
         f"[1:a]{bed_chain}volume={gain:.2f}dB,"
         f"afade=t=in:st=0:d=8[m];"
         f"[0:a][m]amix=inputs=2:duration=longest:normalize=0,"
         f"alimiter=limit=0.85[out]",
         "-map", "[out]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", out])
    print(f"  bed {b_lufs} -> {target_bed:.1f} LUFS "
          f"({headroom_db:.0f} dB under a {v_lufs} LUFS voice, gain {gain:+.1f} dB)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--part", nargs="+", required=True,
                    help="scripts to stitch, in order (globs are expanded by the shell)")
    ap.add_argument("--work", required=True)
    ap.add_argument("--bed", default="yes", choices=["yes", "no"])
    ap.add_argument("--bed-file", default=None,
                    help="real music to loop under the voice (e.g. a Flow Music "
                         "export); omit to pick a validator-passing bed from "
                         "assets/music. There is no synthesised fallback: the "
                         "drone was forbidden, so a clean voice is used instead.")
    ap.add_argument("--bed-headroom", type=float, default=BED_UNDER_VOICE_DB,
                    help="dB the bed sits under the voice (default %(default)s). "
                         "verify_night measures p90-p5 window levels, which reads "
                         "~16 dB lower than this LUFS gap, so a build that fails "
                         "the 30 dB ceiling can be re-cut with a smaller value")
    ap.add_argument("--bed-ledger", default=None,
                    help="JSON file recording which build used which bed, so two "
                         "videos do not share one")
    ap.add_argument("--key", default=None,
                    help="this build's identity for the bed ledger (default: --out)")
    ap.add_argument("--minutes", type=float, default=0.0,
                    help="target length; repeat the pieces until reached "
                         "(a sleep file is meant to be left playing)")
    ap.add_argument("--voice", default=VOICE, help="edge-tts voice")
    ap.add_argument("--hook", default="",
                    help="one-line opening hook spoken before the body "
                         "(the panel's #1 retention lever)")
    ap.add_argument("--timing", action="store_true",
                    help="also emit <out>.timing.json (per-line starts on the "
                         "stitched track) for the kinetic caption renderer")
    a = ap.parse_args()

    scripts = []
    for pat in a.part:
        hits = sorted(glob.glob(pat))
        scripts.extend(hits if hits else [pat])
    if not scripts:
        sys.exit("no scripts matched")
    os.makedirs(a.work, exist_ok=True)

    print(f"building {len(scripts)} pieces")
    infos = [build_part(s, a.work, a.voice, want_timing=a.timing) for s in scripts]

    hook = hook_piece(a.hook, a.work, a.voice, want_timing=a.timing)
    if hook:
        infos = [hook] + infos
        print(f"  hook: {hook['duration_sec']:.0f}s")

    robotic = [i["name"] for i in infos if i.get("provider") == "gtts"]
    if robotic and os.environ.get("REFUSE_GTTS", "") not in ("", "0"):
        sys.exit(f"refusing to ship a gtts narration for {len(robotic)} piece(s) "
                 f"({', '.join(robotic[:3])}): no neural provider answered")

    part_files = [os.path.join(a.work, f"part_{i['name']}.mp3") for i in infos]

    part_files, cycles = sequence_to_length(part_files, a.minutes * 60)
    if a.minutes > 0:
        one_pass = sum(duration(p) for p in part_files)
        print(f"narration {one_pass / 60:.1f} min played once; the bed fills the "
              f"rest of {a.minutes:.0f} min")

    voice = os.path.join(a.work, "voice.wav")
    concat(part_files, voice)
    total = duration(voice)
    print(f"voice track: {total / 60:.1f} min")

    if a.timing:
        n = merge_timing(part_files, a.work, total, a.out + ".timing.json")
        print(f"timing: {n} caption lines -> {a.out}.timing.json")

    mixed = voice
    bed_used = False
    if a.bed == "yes":
        bed = bed_for(plan_lengths(total, a.minutes * 60), a.work, a.bed_file,
                      a.key or a.out, a.bed_ledger)
        if bed:
            mixed = os.path.join(a.work, "mixed.wav")
            mix(voice, bed, mixed, a.bed_headroom)
            bed_used = True
        elif a.minutes > 0:
            # Without a bed the file can only be as long as the narration, and a
            # title that promises more would be a false claim. Refuse instead.
            sys.exit(f"no bed available, so {a.minutes:.0f} min cannot be reached "
                     f"without repeating the narration -- refused")
        else:
            # No real music available: ship the clean narration rather than a hum.
            print("no validator-passing bed in assets/music; shipping the voice "
                  "without a bed (the owner forbade the synthesised drone)",
                  file=sys.stderr)

    # Final master to the YouTube target, folded into one encode.
    make_audio.loudnorm2(mixed, a.out)
    lufs, peak = make_audio.measure(a.out)
    # The mux re-encodes to AAC and verify_night.py refuses anything above -3.0 dBTP,
    # so the audio has to be proven here, before an 80 minute 4K render. Measured
    # 2026-12-12: a -3.0 target came out at -2.98 and the build died after the render.
    if float(peak) > AUDIO_PEAK_MAX:
        sys.exit(f"audio peak {peak} dBFS exceeds {AUDIO_PEAK_MAX}: the mux and "
                 f"verify_night both need headroom below -3.0")
    info = {
        "out": a.out,
        "pieces": [{"name": i["name"], "duration_sec": i["duration_sec"]}
                   for i in infos if not (hook and i is hook)],
        "hook": ({"name": hook["name"], "duration_sec": hook["duration_sec"]}
                 if hook else None),
        "cycles": cycles,
        "duration_sec": round(duration(a.out), 2),
        "minutes": round(duration(a.out) / 60, 1),
        "lufs": lufs,
        "true_peak_dbfs": peak,
        "bed": bed_used,
        "bed_under_voice_db": a.bed_headroom,
        "voice": VOICE,
    }
    json.dump(info, open(a.out + ".info.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(json.dumps({k: info[k] for k in
                      ("minutes", "lufs", "true_peak_dbfs", "bed")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
