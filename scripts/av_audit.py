#!/usr/bin/env python3
"""Hear and see a finished work the way the standards say to hear and see it.

Every number below is taken from a published standard, not invented here:

  * ITU-R BS.1770-5 (2023-11) -- the loudness algorithm: K-weighting, 400 ms blocks at 75%
    overlap, an absolute gate at -70 LUFS and a relative gate 10 LU below the ungated mean,
    and true peak measured by oversampling (4x).
  * EBU R 128 + EBU Tech 3343 -- programme loudness -23 LUFS (+-0.5, +-1 for live), maximum
    true peak -1 dBTP in production and **-2 dBTP where the signal goes through a data-reduction
    codec** (MPEG-1 L2, AC-3), measurement tolerance +-0.3 dB. Loudness Range is defined in
    EBU Tech 3342; Tech 3343 puts ~20 LU as the ceiling for very dynamic material.
  * Platform targets (what our channels actually deliver to): YouTube -14 LUFS, true peak
    -1 dBTP, and YouTube only turns loud content down -- it never boosts -- so a quiet master
    simply plays quiet. Spotify -14 (-2 dBTP if louder than -14), Apple -16, podcasts -16
    stereo / -19 mono.
  * Video quality: ITU-T P.910 is the subjective truth (MOS from >=24 viewers); VMAF and
    ITU-T P.1204 are the objective proxies, and both need either the source or the bitstream.
    For a finished file with no source, the accepted practical QC detectors are the ones
    FFmpeg ships: freezedetect, blackdetect, blurdetect, blockdetect, signalstats.
  * Speech: PESQ (ITU-T P.862) / POLQA (P.863) and STOI need a clean reference we do not have;
    ITU-T P.563 is the single-ended (no reference) model and it separates six distortion
    classes -- background noise, interruptions, signal-correlated noise, robotisation,
    unnatural male and female speech. The measurable cousins of those classes that we can
    compute exactly are: hum (mains pickup), clipping (interruptions/distortion), silence
    (dropouts), and a low-passed spectrum (muffled, i.e. codec- or phone-band).

Exit codes: 0 = PASS, 1 = REFUSE, 2 = BLIND (could not measure -- never a pass).

    python3 scripts/av_audit.py --video work/pcsev/video.mp4
    python3 scripts/av_audit.py --video x.mp4 --json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys

import numpy as np

# --- thresholds, each with the standard it comes from --------------------------------
TARGET_LUFS = -14.0      # platform cluster (YouTube/Spotify/TIDAL), turns-down-only
LUFS_TOLERANCE = 6.0     # we refuse outside -20..-8: below is inaudible on a phone, above is crushed
MAX_TRUE_PEAK = -1.0     # EBU R 128 production ceiling
MAX_TRUE_PEAK_LOSSY = -2.0  # EBU Tech 3343, data-reduction delivery
MAX_LRA = 20.0           # EBU Tech 3343 ceiling for very dynamic material
MAX_SILENCE_SHARE = 0.30  # a work that is mostly silence is not a work
HUM_OVER_LOCAL_DB = 10.0  # measured: clean speech sits at 5-6 dB over its neighbours, an
                          # added 50 Hz tone at 12 dB -- 10 dB is the line between them
MIN_BANDWIDTH_KHZ = 7.5   # ITU-T wideband speech ends at 7 kHz; under that it is a telephone line
WARN_BANDWIDTH_KHZ = 15.0  # a 24 kHz TTS source stops at 12 kHz: report it, do not pretend
MIN_STEREO_CORR = 0.0    # negative correlation = phase-inverted channels
HUM_TOL_HZ = 0.2   # one FFT bin at the 5 s / 48 kHz window (48000/240000): a mains line is
                   # locked to 50.00/60.00 Hz, so it lands in that bin and a tone 0.4 Hz away
                   # does not. At +/-0.5 Hz a 49.6 Hz pad tone was called hum (2026-12-21).
LINE_HALF_HZ = 3.0  # "a line, not a slope": inside +/-3 Hz the strongest bin must hold most
                    # of the energy -- pink noise has the same level at 50 Hz and spreads out
CLIP_RUN = 3             # consecutive full-scale samples = a clipped waveform, not a peak
PATCH = 512              # sharpness/blockiness are measured on native 512-px patches
MIN_SHARPNESS = 6.0      # sharpest patch of a 3x3 grid: 6 means the whole frame is flat
MAX_BLOCKINESS = 1.25    # 16-px boundary gradient 25% over the interior = visible blocks
MAX_BLACK_SHARE = 0.01


def run(cmd: list[str]) -> str:
    return subprocess.run(cmd, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL).stderr or ""


def probe(path: str) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                          "-of", "json", path], capture_output=True, text=True,
                         stdin=subprocess.DEVNULL).stdout
    try:
        return json.loads(out)
    except ValueError:
        return {}


def loudness(path: str) -> dict:
    """BS.1770-5 integrated loudness, LRA and true peak, as FFmpeg's ebur128 implements them."""
    err = run(["ffmpeg", "-nostats", "-hide_banner", "-i", path, "-vn",
               "-af", "ebur128=peak=true", "-f", "null", "-"])
    summary = err[err.rfind("Summary:"):] if "Summary:" in err else ""
    out = {}
    m = re.search(r"I:\s*(-?[\d.]+)\s*LUFS", summary)
    if m:
        out["lufs_i"] = float(m.group(1))
    m = re.search(r"LRA:\s*(-?[\d.]+)\s*LU", summary)
    if m:
        out["lra"] = float(m.group(1))
    m = re.search(r"Peak:\s*(-?[\d.]+)\s*dBFS", summary)
    if m:
        out["true_peak"] = float(m.group(1))
    return out


def pcm(path: str, seconds: float = 60.0, rate: int = 48000) -> np.ndarray:
    """The first `seconds` of audio as float32, shape (n, channels)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-t", str(seconds),
                          "-ac", "2", "-ar", str(rate), "-f", "f32le", "-"],
                         capture_output=True, stdin=subprocess.DEVNULL).stdout
    if not raw:
        return np.zeros((0, 2), dtype=np.float32)
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)


def ltas(path: str, rate: int = 48000, win: float = 5.0, windows: int = 12):
    """Long-term average spectrum over windows spread through the programme.

    One window can land on a quiet passage and misreport the band edges; a programme-level
    figure is what BS.1770 does for loudness, and it is what the band-edge numbers below mean.
    """
    dur = float(probe(path).get("format", {}).get("duration") or 0)
    size = int(rate * win)
    if dur <= 0 or size <= 0:
        return None, None, 0
    ps = np.zeros(size // 2 + 1)
    got = 0
    for i in range(windows):
        t = max(0.0, dur * (i + 0.5) / windows - win / 2)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-t", f"{win}",
                              "-i", path, "-vn", "-ac", "1", "-ar", str(rate),
                              "-f", "f32le", "-"], capture_output=True,
                             stdin=subprocess.DEVNULL).stdout
        x = np.frombuffer(raw, dtype=np.float32)[:size]
        if x.size < size:
            continue
        x = x - x.mean()
        ps += np.abs(np.fft.rfft(x * np.hanning(size))) ** 2
        got += 1
    if not got:
        return None, None, 0
    return ps, np.fft.rfftfreq(size, 1 / rate), got


def audio_metrics(path: str) -> dict:
    m = loudness(path)
    x = pcm(path)
    if x.size == 0:
        return {**m, "blind": "no audio samples decoded"}
    peak = float(np.max(np.abs(x)))
    m["sample_peak"] = round(20 * math.log10(peak) if peak > 0 else -120.0, 2)

    # clipping: runs of full-scale samples (a flat top, not a transient)
    full = np.abs(x) >= 0.999
    runs = 0
    for ch in range(x.shape[1]):
        idx = np.flatnonzero(full[:, ch])
        if idx.size:
            splits = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
            runs += sum(1 for s in splits if len(s) >= CLIP_RUN)
    m["clip_runs"] = int(runs)

    mono = x.mean(axis=1)
    m["silence_share"] = round(float(np.mean(np.abs(mono) < 10 ** (-50 / 20))), 3)

    if np.std(x[:, 0]) > 0 and np.std(x[:, 1]) > 0:
        m["stereo_corr"] = round(float(np.corrcoef(x[:, 0], x[:, 1])[0, 1]), 3)

    # long-term average spectrum: spread windows, the way programme loudness is integrated
    ps, freqs, windows = ltas(path)
    if ps is not None and windows:
        spec = np.sqrt(ps)
        spec_db = 20 * np.log10(np.maximum(spec, 1e-12))
        def tone_over_local(f0: float) -> float:
            # A mains line is locked to the grid: 50.00 or 60.00 Hz, not "somewhere near".
            # Measured 2026-12-15: a +/-3 Hz band refused a 90-minute build for hum 30.9 dB
            # at 61.8 Hz with a harmonic at 123.0 Hz -- that is B1 (61.74 Hz) in the music
            # bed, a semitone above the mains, and no amount of re-rendering removes it.
            band = (freqs >= f0 - HUM_TOL_HZ) & (freqs <= f0 + HUM_TOL_HZ)
            neigh = ((freqs >= f0 - 20) & (freqs <= f0 - 6)) | ((freqs >= f0 + 6) & (freqs <= f0 + 20))
            if not (band.any() and neigh.any()):
                return 0.0
            peak = float(spec_db[band].max())
            if peak <= -70:  # a tone must exist before it can be hum
                return 0.0
            return peak - float(np.median(spec_db[neigh]))

        # Mains hum is a harmonic series, not one tone: the fundamental AND its second
        # harmonic both stand out. A bass note or room rumble raises the fundamental alone,
        # and refusing those would refuse legitimate music beds.
        def line_share(f0: float) -> float:
            """How much of the +/-3 Hz band sits in its strongest bin.

            A mains hum is a line: one bin holds most of the band. Pink noise has
            the same slope at 50 Hz and 100 Hz but spreads across the band, so the
            level test alone called a pink-noise bed "hum" (measured 2026-12-12:
            10.2 dB at 50 Hz on a noise fixture).
            """
            band = (freqs >= f0 - LINE_HALF_HZ) & (freqs <= f0 + LINE_HALF_HZ)
            total_band = float(ps[band].sum())
            return float(ps[band].max()) / total_band if total_band > 0 else 0.0

        hum, hum_hz = 0.0, 0.0
        for f0 in (50.0, 60.0):
            fund, second = tone_over_local(f0), tone_over_local(2 * f0)
            if (fund >= 10.0 and second >= 6.0
                    and line_share(f0) >= 0.25 and line_share(2 * f0) >= 0.25):
                if fund > hum:
                    hum = fund
                    band = (freqs >= f0 - HUM_TOL_HZ) & (freqs <= f0 + HUM_TOL_HZ)
                    hum_hz = float(freqs[band][np.argmax(spec_db[band])])
        m["hum_db_over_local"] = round(hum, 1)
        m["hum_hz"] = round(hum_hz, 1) if hum_hz else None
        total = float(ps.sum()) or 1e-20
        m["hf_share_4k"] = round(float(ps[freqs >= 4000].sum()) / total, 5)
        m["hf_share_10k"] = round(float(ps[freqs >= 10000].sum()) / total, 6)
        m["hf_share_12k"] = round(float(ps[freqs >= 12000].sum()) / total, 6)
        # bandwidth: the highest 1 kHz band still within 40 dB of the loudest band.
        # Speech sits inside a 40 dB window; a band 40 dB under the peak is inaudible, so
        # the last band above that line is where the recording really stops. Measured this
        # way: a 24 kHz source ends at 11-12 kHz, a 3.4 kHz telephone filter at 3 kHz, and
        # a full-band 48 kHz recording keeps going past 15 kHz.
        centres = np.arange(1000, 20001, 1000)
        band = np.array([float(ps[(freqs >= c * 0.9) & (freqs <= c * 1.1)].mean()) if
                         ((freqs >= c * 0.9) & (freqs <= c * 1.1)).any() else 0.0 for c in centres])
        if band.max() > 0:
            alive = centres[10 * np.log10(np.maximum(band, 1e-30) / band.max()) > -40]
            m["bandwidth_khz"] = round(float(alive.max()) / 1000, 1) if alive.size else 0.0
        m["ltas_windows"] = windows
    return m


def _windows(duration: float, cap: float = 600.0) -> list[tuple[float, float]]:
    """Analyse the whole file when it is short; three spread windows when it is long.

    A 42-minute 4K file takes minutes per filter, and QC has to fit in a run. Freeze, black
    and scene cuts are measured the same way inside each window, so a static 42-minute file
    still shows zero cuts and long freezes in every window it is sampled in.
    """
    if duration <= cap:
        return [(0.0, max(duration, 0.1))]
    length = cap / 3
    return [(0.0, length), (duration / 2 - length / 2, length), (duration - length, length)]


def video_metrics(path: str, duration: float) -> dict:
    info = probe(path)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    fmt = info.get("format", {})
    m = {
        "width": int(v.get("width") or 0), "height": int(v.get("height") or 0),
        "codec": v.get("codec_name"), "pix_fmt": v.get("pix_fmt"),
        "bitrate_mbps": round(int(fmt.get("bit_rate") or 0) / 1e6, 2),
        "duration": round(duration, 1),
    }
    try:
        m["fps"] = round(eval(v.get("avg_frame_rate") or "0/1"), 2)
    except (ZeroDivisionError, SyntaxError, TypeError):
        m["fps"] = 0.0

    frozen, black, cuts = 0.0, 0.0, 0
    for start, length in _windows(duration):
        head = ["ffmpeg", "-nostats", "-hide_banner", "-ss", f"{start:.1f}", "-t", f"{length:.1f}",
                "-i", path, "-map", "0:v:0", "-an"]
        err = run(head + ["-vf", "freezedetect=n=0.001:d=2", "-f", "null", "-"])
        frozen += sum(float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", err))
        m["frozen_events"] = m.get("frozen_events", 0) + len(re.findall(r"freeze_start:", err))
        err = run(head + ["-vf", "blackdetect=d=0.5:pix_th=0.10", "-f", "null", "-"])
        black += sum(float(a) - float(b) for b, a in
                     re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err))
        err = run(head + ["-vf", "select='gt(scene,0.30)',metadata=print", "-f", "null", "-"])
        cuts += len(re.findall(r"lavfi.scene_score", err))
    m["frozen_seconds"] = round(frozen, 1)
    m["black_seconds"] = round(black, 1)
    m["scene_cuts"] = cuts

    # motion: median absolute frame-to-frame change on a small, cheap decode
    start, length = _windows(duration)[0]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{min(length, 120):.1f}",
                          "-i", path, "-an", "-vf", "fps=1,scale=320:180,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True,
                         stdin=subprocess.DEVNULL).stdout
    if raw:
        side, h = 320, 180
        n = len(raw) // (side * h)
        if n >= 2:
            fr = np.frombuffer(raw[: n * side * h], dtype=np.uint8).reshape(n, h, side).astype(np.float32)
            m["motion"] = round(float(np.median(np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2)))), 3)

    # sampled frames at native resolution, split into a 3x3 grid: detail can live in
    # one corner (a caption, a ridge line) while the centre patch is flat sky, and a
    # single centre crop called that "soft / upscaled" (measured 2026-11-30: centre 12.6
    # against 196 for the same frame). Sharpness is the sharpest patch; the median says
    # how much of the frame carries detail.
    lap, blk = [], []
    width, height = m["width"], m["height"]
    for start, length in _windows(duration):
        for i in range(3):
            t = start + length * (i + 0.5) / 3
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", path,
                                  "-frames:v", "1", "-vf", "format=gray",
                                  "-f", "rawvideo", "-"], capture_output=True,
                                 stdin=subprocess.DEVNULL).stdout
            if len(raw) < width * height:
                continue
            img = np.frombuffer(raw[: width * height], dtype=np.uint8).reshape(height, width)
            img = img.astype(np.float32)
            # A 320x180 fixture is narrower than the 512-px patch; slicing it produced an
            # empty array and np.convolve raised "a cannot be empty" (measured 2026-12-21).
            patch_size = min(PATCH, width, height) & ~1
            if patch_size < 16:
                continue
            k = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float32)
            for ry in range(3):
                for rx in range(3):
                    y0 = (height - patch_size) * ry // 2
                    x0 = (width - patch_size) * rx // 2
                    patch = img[y0:y0 + patch_size, x0:x0 + patch_size]
                    g = np.abs(np.convolve(patch.ravel(), k.ravel()[::-1], mode="same"))
                    lap.append(float(g.reshape(patch.shape)[1:-1, 1:-1].var()))
                    dx = np.abs(np.diff(patch, axis=1))
                    cols = np.arange(dx.shape[1])
                    edge = dx[:, (cols % 16) == 15].mean()
                    inner = dx[:, (cols % 16) != 15].mean()
                    if inner > 0.5:
                        blk.append(float(edge / inner))
    if lap:
        m["sharpness"] = round(max(lap), 1)
        m["sharpness_median"] = round(float(np.median(lap)), 1)
    if blk:
        m["blockiness"] = round(float(np.median(blk)), 3)
    return m


def audio_problems(m: dict) -> list[str]:
    out = []
    if m.get("blind"):
        return [m["blind"]]
    lufs = m.get("lufs_i")
    if lufs is None:
        out.append("no integrated loudness reading (BS.1770); the meter is blind")
    elif abs(lufs - TARGET_LUFS) > LUFS_TOLERANCE:
        out.append(f"{lufs:.1f} LUFS is {abs(lufs - TARGET_LUFS):.0f} LU from the -14 target; "
                   f"YouTube only turns down, so this plays {'quiet' if lufs < TARGET_LUFS else 'crushed'}")
    tp = m.get("true_peak")
    if tp is not None and tp > MAX_TRUE_PEAK:
        out.append(f"true peak {tp:.1f} dBTP is over the {MAX_TRUE_PEAK} dBTP ceiling (EBU R 128)")
    if m.get("lra") is not None and m["lra"] > MAX_LRA:
        out.append(f"loudness range {m['lra']:.1f} LU is wider than the ~20 LU ceiling (Tech 3343)")
    if m.get("clip_runs"):
        out.append(f"{m['clip_runs']} clipped waveform run(s) -- distortion that cannot be undone")
    if m.get("silence_share", 0) > MAX_SILENCE_SHARE:
        out.append(f"{m['silence_share']:.0%} of the audio is silence (limit {MAX_SILENCE_SHARE:.0%})")
    if m.get("hum_db_over_local", 0) >= HUM_OVER_LOCAL_DB:
        out.append(f"mains hum {m['hum_db_over_local']:.1f} dB at "
                   f"{m.get('hum_hz') or '?'} Hz, above its neighbours (50/60 Hz line)")
    bw = m.get("bandwidth_khz")
    if bw is not None and 0 < bw < MIN_BANDWIDTH_KHZ:
        out.append(f"audio stops at {bw:.0f} kHz (long-term spectrum) -- that is telephone-band, "
                   f"not a soundtrack")
    if m.get("stereo_corr") is not None and m["stereo_corr"] < MIN_STEREO_CORR:
        out.append(f"stereo channels correlate {m['stereo_corr']} -- phase-inverted")
    return out


def audio_warnings(m: dict) -> list[str]:
    """Measured, reported, not fatal: the number the next build should improve."""
    out = []
    bw = m.get("bandwidth_khz")
    if bw is not None and MIN_BANDWIDTH_KHZ <= bw < WARN_BANDWIDTH_KHZ:
        out.append(f"audio stops at {bw:.0f} kHz: a 24 kHz TTS source cannot go past 12 kHz -- "
                   f"ask the voice for a 48 kHz output for 4K sound")
    tp = m.get("true_peak")
    if tp is not None and MAX_TRUE_PEAK_LOSSY < tp <= MAX_TRUE_PEAK:
        out.append(f"true peak {tp:.1f} dBTP: inside R 128 ({MAX_TRUE_PEAK}) but above the "
                   f"{MAX_TRUE_PEAK_LOSSY} dBTP data-reduction ceiling")
    return out


def video_warnings(m: dict) -> list[str]:
    out = []
    if m.get("blockiness") is not None and m["blockiness"] > 1.15:
        out.append(f"blockiness {m['blockiness']}: block edges 15% over the interior, watch it")
    return out


def video_problems(m: dict) -> list[str]:
    out = []
    dur = m.get("duration") or 0
    if m.get("frozen_seconds", 0) >= max(2.0, dur * 0.02):
        out.append(f"{m['frozen_seconds']:.0f}s of frozen picture in {m['frozen_events']} "
                   f"event(s) -- a still frame is not a video")
    if m.get("black_seconds", 0) > max(1.0, dur * MAX_BLACK_SHARE):
        out.append(f"{m['black_seconds']:.0f}s of black frames")
    if m.get("sharpness") is not None and m["sharpness"] < MIN_SHARPNESS:
        out.append(f"sharpness {m['sharpness']} is under {MIN_SHARPNESS} -- the whole frame is flat")
    if m.get("blockiness") is not None and m["blockiness"] > MAX_BLOCKINESS:
        out.append(f"blockiness {m['blockiness']} over {MAX_BLOCKINESS} -- compression blocks visible")
    if m.get("motion") is not None and m["motion"] < 0.5:
        out.append(f"picture is not moving (median frame change {m['motion']} < 0.5)")
    return out


def audit(path: str, with_video: bool = True) -> dict:
    if not os.path.exists(path):
        return {"verdict": "BLIND", "problems": [f"no file at {path}"], "metrics": {}}
    info = probe(path)
    dur = float(info.get("format", {}).get("duration") or 0)
    # A probe that returns nothing (missing ffprobe, an unreadable container) used to leave
    # every metric empty and the verdict PASS -- a file nobody measured reported as clean
    # (measured 2026-12-21 with a broken ffprobe).
    if dur <= 0 or not info.get("streams"):
        return {"verdict": "BLIND", "metrics": {},
                "problems": [f"ffprobe could not read {path}"], "warnings": []}
    try:
        a = audio_metrics(path)
        a["duration"] = round(dur, 1)
        v = video_metrics(path, dur) if with_video else {}
    except Exception as exc:  # noqa: BLE001 - an unmeasurable file is BLIND, not a crash
        return {"verdict": "BLIND", "metrics": {},
                "problems": [f"could not measure: {type(exc).__name__}: {exc}"], "warnings": []}
    problems = audio_problems(a) + (video_problems(v) if with_video else [])
    return {"verdict": "PASS" if not problems else "REFUSE", "problems": problems,
            "warnings": audio_warnings(a) + (video_warnings(v) if with_video else []),
            "metrics": {**a, **v}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--audio-only", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    res = audit(args.video, with_video=not args.audio_only)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        m = res["metrics"]
        print(f"{res['verdict']}: {args.video}")
        print("  " + "  ".join(f"{k}={v}" for k, v in m.items() if v is not None))
        for p in res["problems"]:
            print("  REFUSED: " + p)
        for w in res.get("warnings", []):
            print("  WARN: " + w)
    return 0 if res["verdict"] == "PASS" else (2 if res["verdict"] == "BLIND" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
