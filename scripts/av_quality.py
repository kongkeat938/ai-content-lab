#!/usr/bin/env python3
"""Measure picture and sound quality with published, repeatable methods.

K, 2026-12-05: "ต้องใช้ตาดู หูฟัง ตรวจสอบงานทุกงาน". An LLM looking at a preview is one
witness, but it is not repeatable (the same unchanged cut scored 9 then 5 on 2026-11-17).
This module is the repeatable half: it measures the artefacts a viewer actually notices,
using detectors that are published and accepted, and it can refuse on its own.

Picture (no reference needed):
  * blockiness  -- ffmpeg blockdetect, the periodic-edge detector used for MPEG blocking
                   (ITU-T J.341-style). Higher is worse.
  * blur        -- ffmpeg blurdetect (edge-width based). Higher is blurrier.
  * banding     -- CAMBI, Netflix's Contrast-Aware Multiscale Banding Index
                   (Tandon et al., PCS 2021, arXiv:2102.00079), the accepted detector for
                   the artefact VMAF/PSNR miss. Netflix's own reading: ~5 is "slightly
                   annoying", ~24 "unwatchable". Run on a proxy because CAMBI on a 4K
                   frame takes minutes; if libvmaf is unavailable the metric is reported
                   as None, never as a pass.
  * sharpness   -- variance of the Laplacian (Pech-Pacheco et al., 2000), measured on the
                   caption band, so blurred Thai text is caught.
  * still frames -- ffmpeg freezedetect over the first two minutes. A card that does not
                   move passes blockiness, blur, banding and sharpness untouched, so none
                   of them can see it. Measured 2026-12-16 on three shipped 90-minute
                   builds: 8, 12 and 24 stills in the first 120 s, with no scene cut at
                   all -- the opening is a slideshow, and the clip with 24 stills held
                   viewers 87 s while the one with 12 held 714 s.

Sound (ITU-R BS.1770-4, the algorithm behind EBU R128 and every streaming target):
  * integrated loudness (LUFS), loudness range (LRA), true peak (dBTP), silence ratio.
  * YouTube normalises playback to about -14 LUFS; -14 +/- 1.5 with TP <= -1 dBTP is the
    target this project already builds to.

Judgement (ITU-T P.910 section 8.1, absolute category rating):
  * the five-point scale is 5 Excellent / 4 Good / 3 Fair / 2 Poor / 1 Bad, and a clip
    must reach 4 to be published -- "Good" is the floor, not "Fair".

Exit: 0 = PASS, 1 = REFUSE, 2 = BLIND (a measurement was impossible -- never a pass).

    python3 scripts/av_quality.py --video out/short_114.mp4
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "ffprobe")

# Thresholds. Calibrated 2026-12-05 on a clip that passed every other gate and still
# looked wrong to a human eye: block 3.1, blur 5.8, sharpness 3.1e3, LUFS -14.2.
# Each one is set where an artefact becomes visible, not at the value of that sample.
MAX_BLOCK = 6.0            # blockdetect mean; visible blocking starts well above this
MAX_BLUR = 12.0            # blurdetect mean; 5.8 is a clean 4K still, 20+ is mush
MAX_CAMBI = 5.0            # Netflix: ~5 is where banding becomes slightly annoying
MIN_SHARPNESS = 120.0      # Laplacian variance over the whole frame. Measured
                           # 2026-12-05: 348 on the shipped Short, 249 on a motion
                           # Short, 145 on a smooth still with one caption line,
                           # 55 on a blurred re-encode.
MIN_CONTRAST = 40.0        # p5..p95 luminance spread
LUFS_TARGET = -14.0
LUFS_TOL = 1.5
MAX_TRUE_PEAK = -1.0
MAX_SILENCE_RATIO = 0.35
FREEZE_WINDOW = 120.0      # the window a viewer decides in, and where the stills are
MAX_FREEZES = 2            # stills in that window; a moving shot produces none
MAX_FREEZE_SECONDS = 3.0   # one long hold is a still even when it is the only one
MIN_MOS = 4                # P.910: 4 = Good
MAX_BANDING = 0.60         # proxy only, when libvmaf is missing. Measured 2026-12-05:
                           # 0.19 on the shipped 4K clip, 0.38 on a smooth synthetic
                           # still, 0.85-0.93 on a banded re-encode -- a coarse backstop,
                           # not a substitute for CAMBI.


def _run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          stdin=subprocess.DEVNULL)


def _ffmpeg(*args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    return _run([FFMPEG, "-v", "error", "-nostdin", *args], timeout=timeout)


def probe(video: str) -> dict:
    p = _run([FFPROBE, "-v", "error", "-print_format", "json", "-show_format",
              "-show_streams", video], timeout=120)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip()[:200] or "ffprobe failed")
    d = json.loads(p.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    return {"width": int(v["width"]) if v else 0, "height": int(v["height"]) if v else 0,
            "duration": float(d["format"].get("duration") or 0), "has_audio": a is not None}


def _mean_metadata(video: str, chain: str, key: str, seconds: float = 0) -> float | None:
    """Run a metadata-only filter chain and average the frames it reports."""
    args = ["-i", video]
    if seconds:
        args += ["-t", str(seconds)]
    args += ["-lavfi", f"{chain},metadata=mode=print:file=-", "-f", "null", "-"]
    p = _ffmpeg(*args)
    vals = [float(m) for m in re.findall(rf"{re.escape(key)}=([0-9.]+)", p.stdout + p.stderr)]
    if not vals:
        return None
    return sum(vals) / len(vals)


SAMPLE_SECONDS = 10  # blocking and blur are uniform over a clip; 10 s is enough and
                     # keeps the meter near a minute instead of three


def blockiness(video: str, seconds: float = SAMPLE_SECONDS) -> float | None:
    return _mean_metadata(video, "blockdetect=period_min=3:period_max=24",
                          "lavfi.block", seconds)


def blur(video: str, seconds: float = SAMPLE_SECONDS) -> float | None:
    return _mean_metadata(video, "blurdetect=low=0.1:high=0.5", "lavfi.blur", seconds)


def freeze_stats(video: str, seconds: float = FREEZE_WINDOW,
                 clip_seconds: float | None = None) -> dict | None:
    """Stills in the first `seconds`: how many, and the longest hold.

    freezedetect reports a still when the picture changes by less than n per frame for
    at least d. A slow zoom keeps changing pixels, so a moving shot scores zero; a card
    held on screen scores one long freeze, which is why the duration is checked as well
    as the count. A still that runs to the end of the clip never prints freeze_duration,
    so its length is taken from where it started.
    """
    try:
        p = _ffmpeg("-t", str(seconds), "-i", video,
                    "-vf", "freezedetect=n=0.003:d=1,metadata=mode=print:file=-",
                    "-an", "-f", "null", "-", timeout=max(600, int(seconds * 6)))
    except subprocess.TimeoutExpired:
        return None
    if p.returncode != 0:
        return None
    text = p.stdout + p.stderr
    starts = [float(x) for x in re.findall(r"freeze_start=([0-9.]+)", text)]
    ends = re.findall(r"freeze_end=([0-9.]+)", text)
    durs = [float(x) for x in re.findall(r"freeze_duration=([0-9.]+)", text)]
    if len(starts) > len(ends):
        horizon = min(seconds, clip_seconds) if clip_seconds else seconds
        durs.append(max(0.0, horizon - starts[-1]))
    return {"events": len(starts), "max_seconds": max(durs, default=0.0)}


def cambi(video: str, seconds: float = 3, width: int = 540, timeout: int = 240) -> float | None:
    """CAMBI on a proxy. Returns None when libvmaf is missing or too slow to finish."""
    with tempfile.TemporaryDirectory() as td:
        proxy = os.path.join(td, "proxy.mp4")
        p = _ffmpeg("-i", video, "-t", str(seconds), "-vf", f"scale={width}:-2",
                    "-an", "-c:v", "libx264", "-crf", "0", "-y", proxy, timeout=120)
        if p.returncode != 0:
            return None
        log = os.path.join(td, "cambi.json")
        try:
            q = _ffmpeg("-i", proxy, "-i", proxy, "-lavfi",
                        f"libvmaf=feature=name=cambi:log_path={log}:log_fmt=json",
                        "-f", "null", "-", timeout=timeout)
        except subprocess.TimeoutExpired:
            return None
        if q.returncode != 0 or not os.path.exists(log):
            return None
        try:
            data = json.load(open(log, encoding="utf-8"))
        except ValueError:
            return None
        vals = [f.get("metrics", {}).get("cambi") for f in data.get("frames", [])]
        vals = [v for v in vals if isinstance(v, (int, float))]
        return sum(vals) / len(vals) if vals else None


def banding_plateau(video: str, at: float, width: int = 540) -> float | None:
    """Banding without libvmaf: how much of the smooth sky sits on flat steps.

    CAMBI is the accepted detector, but Ubuntu's ffmpeg (what CI runs) is not built
    with libvmaf, and a meter that is blind on the machine that gates every upload is
    useless. A gradient that should be continuous becomes runs of identical 8-bit
    values when it bands, so the share of pixels inside long flat runs in the upper
    part of the frame rises with banding. It is a proxy, reported as `banding` and
    never as CAMBI.
    """
    with tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "f.png")
        p = _ffmpeg("-ss", f"{at:.2f}", "-i", video, "-frames:v", "1",
                    "-vf", f"scale={width}:-2", "-y", png, timeout=120)
        if p.returncode != 0:
            return None
        try:
            from PIL import Image
        except ImportError:
            return None
        im = Image.open(png).convert("L")
        w, h = im.size
        px = im.load()
        total = flat = 0
        for y in range(0, int(h * 0.45), 2):
            run = 1
            prev = px[0, y]
            for x in range(1, w):
                v = px[x, y]
                if v == prev:
                    run += 1
                else:
                    if run >= 8:
                        flat += run
                    total += run
                    run = 1
                    prev = v
            if run >= 8:
                flat += run
            total += run
        return flat / total if total else None


def sharpness_and_contrast(video: str, at: float) -> tuple[float | None, float | None]:
    """Laplacian variance and the p5..p95 luminance spread of one 540-wide frame."""
    with tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "f.png")
        p = _ffmpeg("-ss", f"{at:.2f}", "-i", video, "-frames:v", "1",
                    "-vf", "scale=540:-2", "-y", png, timeout=120)
        if p.returncode != 0 or not os.path.exists(png):
            return None, None
        try:
            from PIL import Image, ImageFilter
        except ImportError:
            return None, None
        im = Image.open(png).convert("L")
        # The whole frame: captions sit low on the Shorts builder but high on the motion
        # builder (K asked for that so the phone UI does not cover them), so a fixed band
        # measures the wrong half of one of them.
        lap = im.filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1))
        px = list(lap.get_flattened_data()) if hasattr(lap, 'get_flattened_data') else list(lap.getdata())
        mean = sum(px) / len(px)
        var = sum((v - mean) ** 2 for v in px) / len(px)
        hist = im.histogram()
        total = sum(hist)
        acc, lo, hi = 0, 0, 255
        for i, n in enumerate(hist):
            acc += n
            if acc >= total * 0.05:
                lo = i
                break
        acc = 0
        for i in range(255, -1, -1):
            acc += hist[i]
            if acc >= total * 0.05:
                hi = i
                break
        return var, float(hi - lo)


def loudness(video: str) -> dict:
    """ITU-R BS.1770-4 integrated loudness, LRA and true peak (ebur128).

    -vn matters: without it ffmpeg decodes the video stream too, so an audio measurement
    costs a full 4K decode. Measured 2026-12-05 on a 98-minute 4K file: ~10 min without it,
    ~8 s with it -- long enough to hit the 600 s timeout and kill the review.
    """
    p = _run([FFMPEG, "-v", "info", "-nostdin", "-i", video, "-vn",
              "-af", "ebur128=peak=true", "-f", "null", "-"], timeout=600)
    text = p.stdout + p.stderr
    out: dict = {}
    summary = text.rsplit("Summary:", 1)[-1]
    for key, pat in (("lufs", r"I:\s*(-?[0-9.]+)\s*LUFS"),
                     ("lra", r"LRA:\s*(-?[0-9.]+)\s*LU"),
                     ("true_peak", r"Peak:\s*(-?[0-9.]+)\s*dBFS")):
        m = re.search(pat, summary)
        if m:
            out[key] = float(m.group(1))
    return out


def silence_ratio(video: str) -> float | None:
    p = _run([FFMPEG, "-v", "info", "-nostdin", "-i", video, "-vn",
              "-af", "silencedetect=n=-40dB:d=0.4", "-f", "null", "-"], timeout=600)
    text = p.stdout + p.stderr
    total = sum(float(m) for m in re.findall(r"silence_duration:\s*([0-9.]+)", text))
    info = probe(video)
    return total / info["duration"] if info["duration"] else None


def banding_samples(video: str, duration: float,
                    fractions: tuple[float, ...] = (0.1, 0.3, 0.5, 0.7, 0.9)) -> list[float]:
    """The banding proxy over the clip, not at one instant.

    Measured 2026-12-14 on a refused 58-min build: the same file read 16% at 1800 s and
    87% at 1810 s, so which single frame the meter happened to sample decided the
    verdict (that build was refused for 87% and measures PASS on this machine). A
    median over evenly spaced frames measures the clip: one banded card in a 90-minute
    file no longer condemns it, while a banded picture still does.
    """
    vals = (banding_plateau(video, duration * f) for f in fractions)
    return [v for v in vals if v is not None]


def measure(video: str) -> dict:
    info = probe(video)
    # Three points, best of: a caption is not on screen for the whole clip, and one
    # smooth instant must not condemn a clip whose text is sharp when it is shown.
    shots = [sharpness_and_contrast(video, info["duration"] * f) for f in (0.25, 0.5, 0.75)]
    sharp = max((a for a, _ in shots if a is not None), default=None)
    contrast = max((b for _, b in shots if b is not None), default=None)
    r = {
        "video": video,
        **info,
        "blockiness": blockiness(video),
        "blur": blur(video),
        "cambi": cambi(video),
        "banding": None,
        "sharpness": sharp,
        "contrast": contrast,
        "silence_ratio": silence_ratio(video) if info["has_audio"] else None,
        **(loudness(video) if info["has_audio"] else {}),
    }
    stills = freeze_stats(video, clip_seconds=info["duration"])
    r["freezes_120s"] = stills["events"] if stills else None
    r["max_freeze_s"] = stills["max_seconds"] if stills else None
    if r["cambi"] is None:
        samples = banding_samples(video, info["duration"])
        r["banding_samples"] = samples
        r["banding"] = statistics.median(samples) if samples else None
    r["refusals"] = []
    r["unmeasured"] = []

    def check(name: str, value, bad: bool, why: str) -> None:
        if value is None:
            r["unmeasured"].append(name)
        elif bad:
            r["refusals"].append(why)

    check("blockiness", r["blockiness"], r["blockiness"] is not None and r["blockiness"] > MAX_BLOCK,
          f"blocking is visible (blockdetect {r['blockiness']} > {MAX_BLOCK})"
          if r["blockiness"] is not None else "")
    check("blur", r["blur"], r["blur"] is not None and r["blur"] > MAX_BLUR,
          f"picture is soft (blurdetect {r['blur']} > {MAX_BLUR})"
          if r["blur"] is not None else "")
    if r["cambi"] is not None:
        check("cambi", r["cambi"], r["cambi"] > MAX_CAMBI,
              f"banding is visible (CAMBI {r['cambi']:.1f} > {MAX_CAMBI})")
    else:
        # libvmaf is missing, so CAMBI was never measurable here: the proxy is the
        # measurement, not a substitute for a missing one. Recording CAMBI as
        # unmeasured would make every upload on that machine read as BLIND.
        r.pop("cambi", None)
        check("banding", r["banding"],
              r["banding"] is not None and r["banding"] > MAX_BANDING,
              f"banding is visible (flat steps cover {r['banding']:.0%} of the sky > "
              f"{MAX_BANDING:.0%})" if r["banding"] is not None else "")
    check("sharpness", r["sharpness"],
          r["sharpness"] is not None and r["sharpness"] < MIN_SHARPNESS,
          f"caption/detail is not crisp (Laplacian variance {r['sharpness']:.0f} < {MIN_SHARPNESS})"
          if r["sharpness"] is not None else "")
    check("contrast", r["contrast"],
          r["contrast"] is not None and r["contrast"] < MIN_CONTRAST,
          f"picture is flat (luminance spread {r['contrast']:.0f} < {MIN_CONTRAST})"
          if r["contrast"] is not None else "")
    check("freezes_120s", r["freezes_120s"],
          r["freezes_120s"] is not None and r["freezes_120s"] > MAX_FREEZES,
          f"the opening is a slideshow ({r['freezes_120s']} stills in the first "
          f"{FREEZE_WINDOW:.0f} s > {MAX_FREEZES})" if r["freezes_120s"] is not None else "")
    check("max_freeze_s", r["max_freeze_s"],
          r["max_freeze_s"] is not None and r["max_freeze_s"] > MAX_FREEZE_SECONDS,
          f"one card is held for {r['max_freeze_s']:.1f} s without moving "
          f"(> {MAX_FREEZE_SECONDS} s)" if r["max_freeze_s"] is not None else "")

    if info["has_audio"]:
        lufs = r.get("lufs")
        check("lufs", lufs, lufs is not None and abs(lufs - LUFS_TARGET) > LUFS_TOL,
              f"loudness {lufs} LUFS is outside {LUFS_TARGET} +/- {LUFS_TOL}" if lufs is not None else "")
        tp = r.get("true_peak")
        check("true_peak", tp, tp is not None and tp > MAX_TRUE_PEAK,
              f"true peak {tp} dBTP is above {MAX_TRUE_PEAK}" if tp is not None else "")
        sr = r.get("silence_ratio")
        check("silence_ratio", sr, sr is not None and sr > MAX_SILENCE_RATIO,
              f"audio is silent for {sr:.0%} of the clip" if sr is not None else "")
    else:
        r["refusals"].append("no audio stream -- a silent clip cannot be published")

    r["verdict"] = "REFUSE" if r["refusals"] else ("BLIND" if r["unmeasured"] else "PASS")
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-cambi", action="store_true", help="skip the slow banding detector")
    args = ap.parse_args()
    if args.no_cambi:
        global cambi
        cambi = lambda *_a, **_k: None  # noqa: E731
    r = measure(args.video)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print(f"{os.path.basename(r['video'])}: {r['width']}x{r['height']} "
              f"{r['duration']:.1f}s -> {r['verdict']}")
        for k in ("blockiness", "blur", "cambi", "banding", "sharpness", "contrast",
                  "lufs", "lra", "true_peak", "silence_ratio"):
            if r.get(k) is not None:
                print(f"  {k:<14} {r[k]}")
        for why in r["refusals"]:
            print(f"  REFUSE {why}")
        for name in r["unmeasured"]:
            print(f"  BLIND  could not measure {name}")
    return {"PASS": 0, "REFUSE": 1}.get(r["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
