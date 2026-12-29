#!/usr/bin/env python3
"""One short end-to-end run, no upload: spec -> motion -> subtitles -> covers -> av_audit.

This exists so the pipeline can be measured before an episode is committed to. It never uploads and
never publishes; it renders the first `--seconds` of a spec and prints what each stage cost, so the
full-episode estimate comes from a measurement rather than from hope.

    python3 scripts/af_pcsev_dry_run.py content/ep07.json --images-dir /tmp/imgs \
        --out-dir /tmp/dryrun --seconds 60

A segment with no narration audio in the run (no TTS on this box) is reported as a missing track by
`av_audit` -- that is the audit doing its job, not a failure of the render.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_mural_motion as motion  # noqa: E402
import af_pcsev_spec_gate as gate  # noqa: E402
import af_pcsev_thumbnail as thumbs  # noqa: E402
import af_thai_subtitles as subs  # noqa: E402


def segments(spec: dict) -> list[dict]:
    return [s for a in spec.get("acts") or [] for s in (a.get("segments") or [])]


def render_segments(spec: dict, images_dir: str, out_dir: str, limit_sec: float,
                    out_size: tuple[int, int]) -> tuple[list[str], list[tuple[float, float, str]], float]:
    """Each segment becomes one clip; the cues are built from the same durations, so they line up."""
    clips, cues, t0 = [], [], time.time()
    elapsed = 0.0
    for seg in segments(spec):
        if elapsed >= limit_sec:
            break
        dur = min(gate.seconds_for(seg["narration"]), limit_sec - elapsed)
        if dur < 1.0:
            break
        img = os.path.join(images_dir, seg["image_id"])
        clip = os.path.join(out_dir, f"{seg['segment_id']}.mp4")
        motion.render_fast(img, dur, clip, focus=(seg["focus_x"], seg["focus_y"]),
                           out_size=out_size, workdir=os.path.join(out_dir, f"w_{seg['segment_id']}"))
        clips.append(clip)
        cues.append((elapsed, elapsed + dur, seg["narration"]))
        elapsed += dur
    return clips, cues, time.time() - t0


def concat(clips: list[str], out: str) -> None:
    lst = out + ".txt"
    with open(lst, "w") as fh:
        for c in clips:
            fh.write(f"file '{os.path.abspath(c)}'\n")
    subprocess.run([motion.ffmpeg(), "-y", "-v", "error", "-f", "concat", "-safe", "0",
                    "-i", lst, "-c", "copy", out], check=True, stdin=subprocess.DEVNULL)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--images-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--size", default="3840x2160")
    ap.add_argument("--skip-burn", action="store_true")
    a = ap.parse_args(argv)

    spec = json.load(open(a.spec, encoding="utf-8"))
    os.makedirs(a.out_dir, exist_ok=True)
    w, h = (int(v) for v in a.size.lower().split("x"))
    report: dict = {"spec": a.spec, "out_size": a.size, "stages": {}}

    bad = gate.check(spec, [s["image_id"] for s in segments(spec)])
    print("gate: " + ("PASS" if not bad else f"{len(bad)} refusal(s)"))
    for b in bad:
        print(f"  REFUSED: {b}")
    report["gate_refusals"] = bad

    clips, cues, t_render = render_segments(spec, a.images_dir, a.out_dir, a.seconds, (w, h))
    print(f"motion: {len(clips)} segment(s) in {t_render:.1f} s")
    report["stages"]["motion_s"] = round(t_render, 1)
    report["segments"] = len(clips)

    joined = os.path.join(a.out_dir, "video.mp4")
    t = time.time()
    concat(clips, joined)
    report["stages"]["concat_s"] = round(time.time() - t, 1)

    ass_path = os.path.join(a.out_dir, "subs.ass")
    open(ass_path, "w", encoding="utf-8").write(subs.ass(cues))
    t = time.time()
    final = joined
    if not a.skip_burn:
        final = os.path.join(a.out_dir, "video_subs.mp4")
        subs.burn(joined, ass_path, final, fonts_dir=os.path.join(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))), "assets/fonts"))
        report["stages"]["burn_s"] = round(time.time() - t, 1)
    print(f"subtitles: {len(cues)} cue(s), burn {report['stages'].get('burn_s', 'skipped')} s")

    first = segments(spec)[0]
    t = time.time()
    cov = thumbs.compose_both(os.path.join(a.images_dir, first["image_id"]),
                              spec.get("thumbnail_text") or "ทดสอบ", os.path.join(a.out_dir, "thumbs"),
                              (first["focus_x"], first["focus_y"]), (spec.get("thumbnail_text") or "").split(" ")[0])
    report["stages"]["covers_s"] = round(time.time() - t, 1)
    report["covers"] = {k: {"file": v["out"], "bytes": v["bytes"]} for k, v in cov.items()}

    info = motion.probe(final, "stream=width,height,r_frame_rate,nb_frames")
    dur = float(motion.probe(final, "format=duration").get("format", {}).get("duration") or 0)
    report["video"] = {"duration_s": round(dur, 2), "stream": info.get("streams", [{}])[0]}
    audit = os.path.join(os.path.dirname(os.path.abspath(__file__)), "av_audit.py")
    r = subprocess.run([sys.executable, audit, "--video", final, "--json"], capture_output=True, text=True)
    report["av_audit"] = {"exit": r.returncode, "out": (r.stdout or "").strip()[:1200],
                          "err": (r.stderr or "").strip()[:400]}
    report["total_s"] = round(sum(v for k, v in report["stages"].items()), 1)
    report["shots_per_min"] = round(len(clips) / (dur / 60), 1) if dur else None
    report["per_10_min_estimate_min"] = round(report["total_s"] / dur * 600 / 60, 1) if dur else None
    json.dump(report, open(os.path.join(a.out_dir, "report.json"), "w"), ensure_ascii=False, indent=1)

    print(f"video: {dur:.1f} s {report['video']['stream'].get('width')}x"
          f"{report['video']['stream'].get('height')} {report['video']['stream'].get('r_frame_rate')} fps, "
          f"{report['shots_per_min']} shots/min")
    print(f"covers: {[v['bytes'] // 1024 for v in report['covers'].values()]} KB")
    print(f"av_audit: exit {r.returncode} -> {report['av_audit']['out'][:300] or report['av_audit']['err'][:200]}")
    print(f"total {report['total_s']} s for {dur:.0f} s of video -> "
          f"~{report['per_10_min_estimate_min']} min per 10-minute episode")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
