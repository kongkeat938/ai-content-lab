"""Verify a night compilation against the project's definition of done.

Prints the measured numbers and exits non-zero on a hard failure, so "it is
done" is a measurement rather than an assurance. The checks are the ones the
project already holds itself to: loudness, true peak, picture/audio length
agreement, colour range, and a bed that is present but never fights the voice.

Usage:
    python verify_night.py work/night_full/night.mp4
"""
import json
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import encode_budget  # noqa: E402  -- the one floor the builder also reads
import video_grade  # noqa: E402  -- the one grade source (W, H)

LUFS_MIN, LUFS_MAX = -16.0, -12.0
# Measured 2026-12-05: native 4K card 3.3 Mbps, 1080p card upscaled 2.4 Mbps.
# But a 90-minute file cannot reach 2900: the Release cap is 1.8 GB, which over
# 5075 s is 2837 kbps for video AND audio together (measured 2026-12-12: a native
# 4K card build at crf 23 = 2210 kbps, refused after 3.5 h). So this floor only
# catches a picture with no detail at all (a 320x180 card blown up = 54 kbps);
# the upscale itself is now refused at the source, by make_poster(require_native).
MIN_VIDEO_KBPS = encode_budget.MIN_VIDEO_KBPS
TP_MAX = -3.0
DUR_TOL = 1.0
BED_MIN_HEADROOM_DB = 6.0   # bed must sit at least this far under the voice
BED_MAX_HEADROOM_DB = 30.0  # ...but not so far it is inaudible


def probe(path: str) -> dict:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration,bit_rate:stream=codec_type,duration,color_range,color_space,"
         "pix_fmt,width,height,bit_rate,sample_rate,channels",
         "-of", "json", path], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def measure(path: str) -> tuple:
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path,
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    tail = out.split("Summary:")[-1]
    i = None
    p = None
    for line in tail.splitlines():
        if "I:" in line and "LUFS" in line:
            i = line.split("I:")[1].split("LUFS")[0].strip()
        if "Peak:" in line:
            p = line.split("Peak:")[1].split("dBFS")[0].strip()
    return i, p


def pcm(path: str, sr: int = 48000) -> np.ndarray:
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr),
         "-f", "s16le", "-"], capture_output=True)
    return np.frombuffer(r.stdout, dtype="<i2").astype(np.float64) / 32768.0


def dbfs(x: np.ndarray) -> float:
    r = float(np.sqrt(np.mean(x ** 2)))
    return 20 * np.log10(r) if r > 0 else -120.0


def bed_headroom(video: str) -> float:
    """How far the bed sits under the voice, measured in the quietest moments.

    The voice-only track is not kept, so the check uses the mixed track: the
    quietest windows are, by construction, where only the bed plays.
    """
    sr = 48000
    x = pcm(video, sr)
    w = int(0.5 * sr)
    levels = [dbfs(x[i:i + w]) for i in range(0, len(x) - w, w)]
    levels = sorted(levels)
    if not levels:
        return float("nan")
    loud = np.percentile(levels, 90)   # the voice
    quiet = np.percentile(levels, 5)   # the bed alone
    return loud - quiet


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "work/night_full/night.mp4"
    voice = ""
    if "--voice" in sys.argv:
        i = sys.argv.index("--voice")
        voice = sys.argv[i + 1] if len(sys.argv) > i + 1 else ""
        if voice and not os.path.exists(voice):
            print(f"BLIND: no voice track at {voice}", file=sys.stderr)
            return 2
    fails = []
    meta = probe(path)
    streams = {s["codec_type"]: s for s in meta["streams"]}
    vdur = float(streams["video"]["duration"])
    adur = float(streams["audio"]["duration"])

    lufs, tp = measure(path)
    print(f"duration      video {vdur:.3f}s  audio {adur:.3f}s")
    print(f"loudness      {lufs} LUFS   true peak {tp} dBFS")
    print(f"picture       {streams['video']['width']}x{streams['video']['height']}"
          f"  color_range={streams['video'].get('color_range')}")

    if abs(vdur - adur) > DUR_TOL:
        fails.append(f"video/audio length differ by {abs(vdur - adur):.2f}s")
    if lufs is None or not (LUFS_MIN <= float(lufs) <= LUFS_MAX):
        fails.append(f"loudness {lufs} outside {LUFS_MIN}..{LUFS_MAX} LUFS")
    if tp is None or float(tp) > TP_MAX:
        fails.append(f"true peak {tp} above {TP_MAX} dBFS")
    if streams["video"].get("color_range") not in ("tv", "limited"):
        fails.append(f"color_range is {streams['video'].get('color_range')}, expected tv")
    # The owner's minimum bar for EVERY channel: sharp 4K (K, 2026-11-23: "4K
    # เท่านั้นถึงอัพ"), the long-form colour standard. The size is read from the ONE
    # grade source, `video_grade.py`, not hardcoded here -- a literal 1920x1080 hid
    # the 4K switch and failed every compliant render (measured 2026-11-24).
    want = (video_grade.W, video_grade.H)
    got = (streams["video"].get("width"), streams["video"].get("height"))
    if got != want:
        fails.append(f"picture is {got[0]}x{got[1]}, expected {want[0]}x{want[1]}")
    # Size alone does not make 4K: measured 2026-12-05 on the live uploads, every
    # long-form was 3840x2160 but 1.7-2.2 Mbps, because the card was a 1920x1080
    # render blown up 2x -- YouTube never offered 2160p. A native 4K card at the
    # same CRF measured 3.3 Mbps, so anything under this floor is an upscale.
    kbps = int(streams["video"].get("bit_rate") or 0) / 1000.0
    if not kbps:
        # CRF encodes often omit the stream tag; the container average is the same
        # measurement and the file size over duration is the last honest fallback.
        kbps = int(meta.get("format", {}).get("bit_rate") or 0) / 1000.0
    if not kbps:
        try:
            kbps = os.path.getsize(path) * 8 / vdur / 1000.0
        except OSError:
            kbps = 0.0
    print(f"video bitrate {kbps:.0f} kbps")
    if not kbps:
        # A missing bitrate must not read as "fine" -- that is how the 1080p
        # upscales shipped as 4K.
        fails.append("no video bitrate in the file: cannot tell 4K from an upscale")
    elif kbps < MIN_VIDEO_KBPS:
        fails.append(f"bitrate {kbps:.0f} kbps < {MIN_VIDEO_KBPS:.0f}: the picture has "
                     f"no detail -- an upscaled card, not 4K")
    # K, 2026-12-08: 4K in the sound too. A 192k/44.1k mono track reads as a
    # phone recording next to a 4K picture, so the mix is measured, not assumed.
    a = streams["audio"]
    sr, ch = int(a.get("sample_rate") or 0), int(a.get("channels") or 0)
    akbps = int(a.get("bit_rate") or 0) / 1000.0
    print(f"audio {sr} Hz {ch}ch {akbps:.0f} kbps")
    # A missing field is BLIND, not "fine": measured 2026-12-14, the probe never
    # asked for sample_rate/channels, so these two checks could not fail at all.
    if not sr:
        fails.append("no audio sample rate in the file: cannot tell 48 kHz from a phone track")
    elif sr != 48000:
        fails.append(f"audio {sr} Hz, not 48000")
    if not ch:
        fails.append("no audio channel count in the file: cannot tell stereo from mono")
    elif ch != 2:
        fails.append(f"audio {ch} channel(s), not stereo")
    if not akbps:
        fails.append("no audio bitrate in the file: cannot tell 256k from a phone track")
    elif akbps < 192:
        fails.append(f"audio {akbps:.0f} kbps < 192")
    if streams["video"].get("pix_fmt") != "yuv420p":
        fails.append(f"pix_fmt is {streams['video'].get('pix_fmt')}, expected yuv420p")
    if streams["video"].get("color_space") not in ("bt709", None, "unknown"):
        fails.append(f"color_space is {streams['video'].get('color_space')}, expected bt709")

    # A bedtime track whose air is half silence has no listener to keep: measured 2026-12-28,
    # a clause-per-line script gave 66% speech with a one-second hole every two seconds.
    # The measurement must be the VOICE track, never the finished mix: the music bed fills every
    # hole, and the same 66% metronome read 81% once a -16 dB bed was mixed in (measured the same
    # day) -- a check on the mix would pass the very file this rule exists to refuse.
    import audio_flow_guard as FLOW
    if not voice:
        fails.append("the flow check has no voice track to measure (pass --voice "
                     "<work>/voice.wav): the music bed hides every hole, so the mix cannot "
                     "answer whether the narration breathes")
        print("speech ratio  BLIND -- no voice track given")
    else:
        flow = FLOW.measure(voice)
        print(f"speech ratio  {flow['speech_ratio'] * 100:.0f}%  "
              f"({len(flow['gaps'])} gap(s), longest "
              f"{max((b - a for a, b in flow['gaps']), default=0):.1f}s)  [voice track]")
        fails.extend(FLOW.check(flow))

    head = bed_headroom(path)
    print(f"bed headroom  {head:.1f} dB under the voice")
    if not (BED_MIN_HEADROOM_DB <= head <= BED_MAX_HEADROOM_DB):
        fails.append(f"bed headroom {head:.1f} dB outside "
                     f"{BED_MIN_HEADROOM_DB}..{BED_MAX_HEADROOM_DB}")

    print(json.dumps({"verdict": "pass" if not fails else "fail", "failures": fails}))
    for f in fails:
        print(f"  FAIL: {f}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
