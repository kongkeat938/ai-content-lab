#!/usr/bin/env python3
"""Watch and listen to a finished clip before it may be uploaded.

K, 2026-12-03: "ต้องดูและฟังจริง ๆ ทำคลิป ถึงอัพได้" -- the metrics in upload_gate.py prove a
file is 4K and not a duplicate; they cannot see a frozen picture, a black card, Thai text that
runs off the frame, or a clip with no sound. This does what a person does: plays the clip.

Two layers, because only one of them is repeatable:

  * deterministic (refuses on its own): no audio stream, silent audio, a frozen picture, a
    black frame. ffmpeg measures these, so the verdict is the same every run.
  * a model that watches and listens (Gemini, free tier): does the picture match the story,
    is the Thai text readable, does the sound belong to the clip. Its score is NOT
    reproducible -- measured 2026-11-17, the same unchanged cut scored 9 then 5 -- so it is
    asked for a reason and a verdict, and a REFUSE is honoured while a PASS still has to
    survive the deterministic layer.

Exit: 0 = PASS (upload may proceed), 1 = REFUSE, 2 = BLIND (could not measure -- never a pass).

    python3 scripts/watch_listen.py --video work/motion_publish/202/motion_202.mp4 \
        --expect "เรื่องสั้นธรรมะ: ความโกรธ" --record
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gemini_text  # noqa: E402
import sense  # noqa: E402

# One model, one daily budget: measured 2026-12-05, the free tier allows 500 requests
# per day PER MODEL ("GenerateRequestsPerDayPerProjectPerModel-FreeTier"), and a single
# exhausted model took the whole rail down for 38 hours. The chain now walks models that
# the image and script rails do not touch, so a spent budget costs a retry, not a channel.
MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-flash-lite-latest",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-flash-latest",
    "gemini-2.5-flash",
)
REVIEW_DIR = os.path.join(ROOT, "content", "review_gate")
SILENCE_DB = -45.0          # mean volume below this is a clip nobody can hear
PREVIEW_SECONDS = 60
PREVIEW_MAX_BYTES = 15 * 1024 * 1024

RUBRIC = """คุณกำลังดูและฟังคลิปที่ตัดเสร็จแล้ว ก่อนตัดสินใจอัปโหลดขึ้น YouTube

ดูภาพ: ภาพตรงกับเรื่องที่บอกไหม ข้อความไทยอ่านออกและไม่ล้นเฟรม ภาพมีการเคลื่อนไหวหรือเป็นการ์ดนิ่งค้าง
ฟังเสียง: ได้ยินไหม เป็นดนตรี เสียงพูด หรือความเงียบ มีเสียงแตก/ปี๊บไหม เสียงเข้าคู่กับภาพไหม

ให้คะแนนคุณภาพโดยรวมแบบ ACR 5 ระดับ (ITU-T P.910 §8.1) — ต้องมีคำอธิบายกำกับ:
5 = Excellent (คมชัด สีสวย เสียงชัด ไม่มีที่ติ)
4 = Good (ดีชัดเจน มีตำหนิเล็กน้อยที่มองข้ามได้)
3 = Fair (พอใช้ เห็นตำหนิชัด แต่ยังดูได้)
2 = Poor (ตำหนิรบกวนการดู/การฟัง)
1 = Bad (ดูไม่ได้)

ตอบเป็น JSON เท่านั้น ห้ามมีข้อความอื่น:
{"picture_matches_topic": true/false, "text_readable": true/false, "motion_visible": true/false,
 "audio_audible": true/false, "audio_kind": "music|speech|silence|noise",
 "mos": 1-5, "score": 0-10, "reasons": ["...", "..."], "verdict": "PASS" หรือ "REFUSE"}

REFUSE ถ้า: ภาพไม่ตรงเรื่อง, ข้อความอ่านไม่ออก, ภาพนิ่งค้างทั้งคลิป, ไม่มีเสียง, mos < 4, หรือ score < 6"""


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)


def probe(video: str) -> dict:
    out = run(["ffprobe", "-v", "error", "-show_entries",
               "format=duration:stream=codec_type,width,height",
               "-of", "json", video])
    if out.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {(out.stderr or '').strip()[:160]}")
    data = json.loads(out.stdout or "{}")
    streams = data.get("streams") or []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    return {
        "duration": float((data.get("format") or {}).get("duration") or 0),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "width": int(video_stream.get("width") or 0),
        "height": int(video_stream.get("height") or 0),
    }


def mean_volume(video: str) -> float | None:
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", video, "-map", "0:a:0",
               "-af", "volumedetect", "-f", "null", "-"])
    m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?) dB", (out.stderr or ""))
    return float(m.group(1)) if m else None


def black_seconds(video: str) -> float:
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", video,
               "-vf", "blackdetect=d=1:pix_th=0.10", "-map", "0:v:0", "-f", "null", "-"])
    spans = []
    for m in re.finditer(r"black_duration:\s*(\d+(?:\.\d+)?)", out.stderr or ""):
        spans.append(float(m.group(1)))
    return max(spans) if spans else 0.0


def make_preview(video: str, duration: float, out_path: str) -> str:
    """Small enough to send inline, still the real clip: picture and sound.

    Four continuous 3 s clips from four points in the file, not one frame per
    duration/12. The old shape produced a 12-frame slideshow (fps = 0.02 for a 10 min
    file), so a slow Ken Burns move arrived at the reviewer as still frames and every
    drifting long-form was refused as "ภาพนิ่งค้างตลอดทั้งคลิป" (measured 2026-12-14:
    median frame change 1.42, a visible zoom, still judged still). Each clip now keeps
    12 fps, so the reviewer sees the movement it is asked to judge.
    """
    seg = 3.0
    points = [duration * f for f in (0.08, 0.36, 0.64, 0.92)]
    with tempfile.TemporaryDirectory() as td:
        parts = []
        for i, t in enumerate(points):
            part = os.path.join(td, f"p{i}.mp4")
            run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, t - 1.5):.2f}", "-i", video,
                 "-t", f"{seg:.2f}", "-vf", "scale=480:-2:flags=lanczos,fps=12",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "32",
                 "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "16000", part])
            if os.path.exists(part) and os.path.getsize(part) > 0:
                parts.append(part)
        if not parts:
            raise RuntimeError("could not build a preview")
        lst = os.path.join(td, "parts.txt")
        with open(lst, "w") as fh:
            for p in parts:
                fh.write(f"file '{p}'\n")
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
             "-c", "copy", out_path])
    if not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
        raise RuntimeError("could not build a preview")
    if os.path.getsize(out_path) > PREVIEW_MAX_BYTES:
        run(["ffmpeg", "-y", "-v", "error", "-i", out_path, "-t", "30",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "36",
             "-c:a", "aac", "-b:a", "48k", out_path + ".small.mp4"])
        os.replace(out_path + ".small.mp4", out_path)
    return out_path


def ask_model(preview: str, expect: str, key: str) -> tuple[str, str]:
    payload = base64.b64encode(open(preview, "rb").read()).decode()
    parts = [
        {"text": RUBRIC + (f"\n\nเรื่องที่ควรเป็น: {expect}" if expect else "")},
        {"inline_data": {"mime_type": "video/mp4", "data": payload}},
    ]
    body = {"contents": [{"parts": parts}], "generationConfig": {"temperature": 0.1}}
    last = ""
    for model in MODELS:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/{model}"
               f":generateContent?key={key}")
        for attempt in (1, 2):
            try:
                req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=180) as fh:
                    return model, gemini_text.text_of(json.load(fh))
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:400]
                last = f"{model}: HTTP {exc.code}"
                # A per-day budget does not clear in seconds: go straight to the next
                # model. Anything else (a per-minute burst) is worth one short wait.
                if "PerDay" in detail or exc.code == 404:
                    break
                if attempt == 1:
                    time.sleep(6)
            except Exception as exc:  # noqa: BLE001
                last = f"{model}: {type(exc).__name__}: {exc}"
                break
    raise RuntimeError(last)


def parse_answer(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def md5_of(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def review(video: str, expect: str = "", use_model: bool = True) -> dict:
    info = probe(video)
    result: dict = {"video": video, "md5": md5_of(video), **info, "refusals": [], "model": None}

    if not info["has_audio"]:
        result["refusals"].append("no audio stream -- a silent clip cannot be published")
    else:
        vol = mean_volume(video)
        result["mean_volume_db"] = vol
        if vol is None:
            result["refusals"].append("BLIND: could not measure the audio level")
        elif vol < SILENCE_DB:
            result["refusals"].append(f"audio is silent ({vol:.1f} dB < {SILENCE_DB} dB)")

    # ffmpeg's freezedetect passed a still-image video here (0.0s), so the picture is
    # measured the way sense.py already measures it: the median difference between
    # consecutive 64x36 grey frames. The floor is sense's own refusal floor -- using its
    # 0.5 "moving" report label refused every drift-built long-form (measured 2026-12-05).
    motion = sense.movement(video, min(info["duration"], 120))
    result["motion"] = motion
    if "error" in motion:
        result["refusals"].append(f"BLIND: cannot see the picture ({motion['error']})")
    else:
        frozen = sense.freeze_reason(motion)
        if frozen:
            result["refusals"].append(f"picture is not moving: {frozen}")

    black = black_seconds(video)
    result["longest_black_seconds"] = black
    if black >= max(2.0, info["duration"] * 0.3):
        result["refusals"].append(f"black for {black:.1f}s")

    # Objective artefacts, from published detectors (see av_quality.py). A model can
    # miss a soft picture or a banded sky; these numbers cannot, and they repeat.
    try:
        import av_quality
        q = av_quality.measure(video)
        result["objective"] = {k: q.get(k) for k in
                               ("blockiness", "blur", "cambi", "sharpness", "contrast",
                                "lufs", "lra", "true_peak", "silence_ratio", "verdict")}
        result["refusals"].extend(q["refusals"])
        if q["verdict"] == "BLIND":
            result["refusals"].append(
                "BLIND: the objective meter could not measure " + ", ".join(q["unmeasured"]))
    except Exception as exc:  # noqa: BLE001 - a meter that dies must never pass a clip
        result["refusals"].append(f"BLIND: objective meter failed ({type(exc).__name__}: {exc})")

    if use_model:
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            result["refusals"].append("BLIND: GEMINI_API_KEY not set -- nobody watched the clip")
        else:
            with tempfile.TemporaryDirectory() as td:
                preview = make_preview(video, info["duration"], os.path.join(td, "preview.mp4"))
                model, answer = ask_model(preview, expect, key)
            result["model"] = model
            result["model_text"] = answer[:2000]
            seen = parse_answer(answer)
            result["seen"] = seen
            if seen is None:
                result["refusals"].append("BLIND: the model did not answer in the required shape")
            else:
                if seen.get("verdict") != "PASS":
                    result["refusals"].append(
                        "the reviewer refused: " + "; ".join(seen.get("reasons") or [])[:300])
                if not seen.get("audio_audible", True):
                    result["refusals"].append("the reviewer could not hear the audio")
                if not seen.get("motion_visible", True):
                    result["refusals"].append("the reviewer saw a still picture")
                mos = seen.get("mos")
                if isinstance(mos, (int, float)) and mos < 4:
                    result["refusals"].append(
                        f"the reviewer scored it {mos}/5 on the ACR scale (floor is 4 = Good)")

    blind = any(r.startswith("BLIND") for r in result["refusals"])
    result["verdict"] = "BLIND" if blind else ("REFUSE" if result["refusals"] else "PASS")
    return result


def record(result: dict) -> str:
    os.makedirs(REVIEW_DIR, exist_ok=True)
    path = os.path.join(REVIEW_DIR, result["md5"] + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", required=True)
    ap.add_argument("--expect", default="", help="what the clip is supposed to be about")
    ap.add_argument("--no-model", action="store_true", help="deterministic checks only")
    ap.add_argument("--record", action="store_true", help="save the verdict for the upload gate")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if not os.path.exists(a.video):
        print(f"REFUSE: no such file {a.video}", file=sys.stderr)
        return 1
    try:
        result = review(a.video, a.expect, use_model=not a.no_model)
    except Exception as exc:  # noqa: BLE001 - a broken measurement is never a pass
        print(f"BLIND: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    if a.record and result["verdict"] != "BLIND":
        result["recorded_at"] = __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(timespec="seconds")
        result["review_path"] = record(result)

    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        seen = result.get("seen") or {}
        print(f"{result['verdict']}: {a.video}")
        print(f"  duration {result['duration']:.1f}s  audio {result.get('mean_volume_db')} dB  "
              f"motion {result['motion'].get('median_diff')}  black {result['longest_black_seconds']:.1f}s")
        if seen:
            print(f"  reviewer ({result['model']}): score {seen.get('score')}/10, "
                  f"audio={seen.get('audio_kind')}, motion={seen.get('motion_visible')}, "
                  f"text_readable={seen.get('text_readable')}")
            for r in (seen.get("reasons") or [])[:3]:
                print("   -", r)
        for r in result["refusals"]:
            print("  REFUSED:", r)
        if result.get("review_path"):
            print("  recorded:", result["review_path"])
    return 0 if result["verdict"] == "PASS" else (2 if result["verdict"] == "BLIND" else 1)


if __name__ == "__main__":
    sys.exit(main())
