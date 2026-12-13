#!/usr/bin/env python3
"""May this clip be uploaded? K's three rules, in one place.

K (2026-11-23): "ต้อง 4k เท่านั้นถึงอัพขึ้นได้ ห้ามซ้ำ ทั้งภาพ ดนตรี บท" --
4K only, and nothing repeated: not the pictures, not the music, not the script.

So this is the gate an upload has to pass, and every reason it can say no is
measurable on the files themselves:

  * **4K only** -- long-form 3840x2160, a Short 2160x3840. A 1080p file is not
    "almost 4K", it is refused.
  * **no repeated picture** -- the md5 of every scene is checked against the
    channel's art ledger; a frame that already carried another video is refused.
  * **no repeated music** -- the bed is checked against the bed ledger; a track
    that already plays under another video id is refused (a re-render of the
    same id may keep its own bed).
  * **no repeated script** -- the narration is compared with every published
    script by character n-grams (Thai has no spaces, so words would fail): a
    script that is half the same as one already out is refused.

    python3 scripts/upload_gate.py --kind short --video out.mp4 --sid 191 \\
        --art-ledger content/art_ledger_dharma.json --bed-ledger content/bed_ledger_dharma.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

# K's bar, per orientation. A file must MEET it; there is no tolerance band.
FOUR_K = {"long": (3840, 2160), "short": (2160, 3840)}
DUP_THRESHOLD = 0.45          # share of 4-gram overlap that counts as the same script
PHASH_NEAR = 64               # 16x16 dHash bits; 0 = identical, 256 = unrelated.
                              # Measured 2026-12-13: two clips built from the old
                              # night-mountain template sat at 61/256, while
                              # unrelated scenes measured 75-152.


def probe(path: str) -> tuple[int, int, str | None]:
    """Width, height and pix_fmt of the first video stream (0,0,None if unknown)."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,pix_fmt", "-of", "json", path],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, check=True).stdout
        s = (json.loads(out).get("streams") or [{}])[0]
        return int(s.get("width") or 0), int(s.get("height") or 0), s.get("pix_fmt")
    except (OSError, subprocess.CalledProcessError, ValueError):
        return 0, 0, None


def missing_binary() -> str | None:
    """The first measurement binary that is not installed, or None.

    Measured 2026-12-05: a runner without ffmpeg made this gate say "cannot read a video
    stream", which reads as a corrupt clip; the real fault was the environment, and the
    rail stayed red for hours while the finished file was held.
    """
    for name in ("ffprobe", "ffmpeg"):
        if not shutil.which(name):
            return name
    return None


def resolution_problems(path: str, kind: str) -> list[str]:
    blind = missing_binary()
    if blind:
        return [f"BLIND: {blind} is not installed -- install ffmpeg; the file cannot be measured"]
    want_w, want_h = FOUR_K[kind]
    w, h, _ = probe(path)
    if not w or not h:
        return [f"cannot read a video stream from {os.path.basename(path)}"]
    if w < want_w or h < want_h:
        return [f"{w}x{h} is not 4K for a {kind} (needs {want_w}x{want_h})"]
    return []


def audio_problems(path: str) -> list[str]:
    """K, 2026-11-30: 4K picture AND 4K sound. A file with no audio stream is not a work."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
             "stream=codec_name,channels,sample_rate", "-of", "json", path],
            capture_output=True, text=True, stdin=subprocess.DEVNULL, check=True).stdout
        streams = json.loads(out).get("streams") or []
    except (OSError, subprocess.CalledProcessError, ValueError):
        return [f"cannot read an audio stream from {os.path.basename(path)}"]
    if not streams:
        return [f"{os.path.basename(path)} has no audio stream -- a silent clip is not a work"]
    a = streams[0]
    problems = []
    if int(a.get("channels") or 0) < 2:
        problems.append(f"audio is mono ({a.get('channels')} channel); stereo or better is the bar")
    rate = int(a.get("sample_rate") or 0)
    if rate and rate < 44100:
        problems.append(f"audio is {rate} Hz; 44.1 kHz or better is the bar")
    return problems


def measured_problems(path: str, with_video: bool = True) -> tuple[list[str], list[str]]:
    """The standards-based hearing and seeing check (scripts/av_audit.py).

    Loudness, true peak, LRA, clipping, hum, silence and band edge from ITU-R BS.1770-5 /
    EBU R 128 / Tech 3343; freeze, black, motion, sharpness and block edges from the QC
    detectors the standards community uses on finished files. Returns (problems, warnings):
    a warning is a measured number the next build should improve, not a reason to block.
    """
    try:
        import av_audit
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import av_audit
    res = av_audit.audit(path, with_video=with_video)
    if res["verdict"] == "BLIND":
        return res["problems"], []
    return res["problems"], res.get("warnings", [])


def quality_problems(path: str, kind: str | None = None) -> list[str]:
    """The measured 4K bar on the finished file, not on the builder's intent.

    Measured 2026-12-05: every publisher asked the reviewer and none asked ffprobe, so a
    1080p file with a PASS review would have uploaded. kind is inferred from the shape when
    it is not given: taller than wide is a Short, otherwise long-form.
    """
    blind = missing_binary()
    if blind:
        return [f"BLIND: {blind} is not installed -- install ffmpeg; the file cannot be measured"]
    w, h, _ = probe(path)
    if not w or not h:
        return [f"cannot read a video stream from {os.path.basename(path)}"]
    kind = kind or ("short" if h > w else "long")
    want_w, want_h = FOUR_K[kind]
    problems = []
    if w < want_w or h < want_h:
        problems.append(f"{w}x{h} is not 4K for a {kind} (needs {want_w}x{want_h})")
    problems += audio_problems(path)
    measured, _warnings = measured_problems(path, with_video=False)
    problems += [p for p in measured if p not in problems]
    return problems


def _norm_title(text: str) -> str:
    t = (text or "").lower().replace("#shorts", "")
    return re.sub(r"[^0-9a-zก-๙]+", "", t)


def published_titles(manifests: str | None = None) -> list[tuple[str, str]]:
    """Every (title, video_id) the manifests say is already live on a channel."""
    import glob
    out = []
    for path in glob.glob(manifests or os.path.join(ROOT, "content", "*_publish.json")):
        try:
            data = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for v in data.get("videos") or []:
            if v.get("video_id") and v.get("title"):
                out.append((v["title"], v["video_id"]))
    return out


def duplicate_problems(title: str | None, published=None) -> list[str]:
    """K, 2026-11-23: ห้ามซ้ำ. A second video with the same title is a repeat by definition.

    Read from the publish manifests, so it needs no API call and no new bookkeeping: every
    entry with a video_id is a video a stranger can already watch.
    """
    key = _norm_title(title or "")
    if not key:
        return []
    for other, vid in (published if published is not None else published_titles()):
        if _norm_title(other) == key:
            return [f"a video with this exact title is already live ({vid})"]
    return []


def precheck(path: str, kind: str | None = None, reviews_dir: str | None = None,
             title: str | None = None, published=None) -> list[str]:
    """What every upload path calls: 4K picture and sound, nobody has seen it yet, and it is watched."""
    return (quality_problems(path, kind) + duplicate_problems(title, published)
            + review_problems(path, reviews_dir=reviews_dir))


def md5_of(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def phash_bytes(data: bytes, n: int = 16) -> str:
    """A 16x16 difference hash: the picture's structure, not its exact bytes.

    The md5 ledger only catches a byte-identical file. Two procedural scenes from
    the same template differ in hue and grain, so their md5s differ while the
    composition is the same; this is the hash that catches that (2026-12-13).
    """
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("L").resize((n + 1, n), Image.LANCZOS)
    px = list(im.getdata())
    bits = 0
    for r in range(n):
        row = r * (n + 1)
        for c in range(n):
            bits = (bits << 1) | (px[row + c] < px[row + c + 1])
    return f"{bits:0{n * n // 4}x}"


def phash(path: str) -> str:
    with open(path, "rb") as fh:
        return phash_bytes(fh.read())


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def image_problems(md5s: list[str], ledger: dict, sid: str | None = None,
                   images=()) -> list[str]:
    """A picture that already carried another video is a repeat."""
    used = ledger.get("md5", {}) if isinstance(ledger, dict) else {}
    out = []
    for m in md5s:
        owner = used.get(m)
        if owner and str(owner) != str(sid):
            out.append(f"picture {m[:8]} already used by {owner}")
    seen = ledger.get("phash", {}) if isinstance(ledger, dict) else {}
    for path in images:
        try:
            h = phash(path)
        except OSError:
            continue
        for other, owner in seen.items():
            clip = str(owner).split("#")[0]
            if clip == str(sid):
                continue
            d = hamming(h, other)
            if d <= PHASH_NEAR:
                out.append(f"picture {os.path.basename(path)} is {d}/256 bits from "
                           f"{clip}'s -- too close to reuse")
                break
    return out


def music_problems(bed: str | None, ledger: dict, sid: str | None = None) -> list[str]:
    used = ledger.get("beds", {}) if isinstance(ledger, dict) else {}
    if not bed:
        return []
    owner = used.get(os.path.basename(bed))
    if owner and str(owner) != str(sid):
        return [f"music {os.path.basename(bed)} already plays under {owner}"]
    return []


def _norm(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", text or "")


def _grams(text: str, n: int = 4) -> set[str]:
    t = _norm(text)
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def similarity(a: str, b: str) -> float:
    ga, gb = _grams(a), _grams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def script_problems(text: str, published: list[tuple[str, str]]) -> list[str]:
    """`published` is [(label, narration)]. Half-shared is a repeat."""
    out = []
    for label, other in published:
        share = similarity(text, other)
        if share >= DUP_THRESHOLD:
            out.append(f"script is {share:.0%} the same as {label}")
    return out


def script_text(script: dict) -> str:
    return " ".join([str(script.get("hook", "")), *map(str, script.get("lines", [])),
                     str(script.get("cta", ""))])


def load_ledger(path: str) -> dict:
    if not path or not os.path.exists(path):
        return {}
    try:
        return json.load(open(path, encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_ledger(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def record_art(path: str, md5s, owner: str) -> list[str]:
    """Claim these pictures for `owner`. Returns the clashes (another video's art)."""
    data = load_ledger(path)
    used = data.setdefault("md5", {})
    clashes = [f"picture {m[:8]} already used by {used[m]}"
               for m in md5s if m in used and str(used[m]) != str(owner)]
    for m in md5s:
        used.setdefault(m, str(owner))
    save_ledger(path, data)
    return clashes


def record_bed(path: str, bed: str, owner: str) -> list[str]:
    data = load_ledger(path)
    used = data.setdefault("beds", {})
    name = os.path.basename(bed)
    clash = used.get(name)
    if clash and str(clash) != str(owner):
        return [f"music {name} already plays under {clash}"]
    used.setdefault(name, str(owner))
    save_ledger(path, data)
    return []


def published_texts(path: str) -> list[tuple[str, str]]:
    return [(k, v) for k, v in (load_ledger(path).get("scripts") or {}).items()]


def record_script(path: str, owner: str, text: str) -> list[str]:
    """Claim this narration for `owner`. Refuses a script that is half another's."""
    if not text:
        return []
    clashes = script_problems(text, [(k, v) for k, v in published_texts(path) if k != str(owner)])
    if clashes:
        return clashes
    data = load_ledger(path)
    data.setdefault("scripts", {})[str(owner)] = text
    save_ledger(path, data)
    return clashes


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REVIEW_DIR = os.path.join(ROOT, "content", "review_gate")
REVIEW_MAX_AGE_HOURS = 48


def review_problems(video: str, reviews_dir: str | None = None,
                    max_age_hours: float = REVIEW_MAX_AGE_HOURS) -> list[str]:
    """K, 2026-12-03: a clip is watched and heard before it may be uploaded.

    watch_listen.py writes content/review_gate/<md5>.json (content/reviews is another
    tool's channel report -- one folder, one meaning). The gate refuses when that file is
    missing, is about a different file, is older than the window, or says anything other
    than PASS -- so a stale or borrowed verdict cannot authorise an upload.
    """
    if not os.path.exists(video):
        return [f"no file to review at {video}"]
    digest = md5_of(video)
    path = os.path.join(reviews_dir or REVIEW_DIR, digest + ".json")
    if not os.path.exists(path):
        return [f"nobody watched this clip: no review for {os.path.basename(video)} "
                f"({digest[:8]}); run scripts/watch_listen.py --video <file> --record"]
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"the review for {digest[:8]} cannot be read ({exc}) -- blind, not clean"]
    reasons = []
    if data.get("md5") != digest:
        reasons.append(f"the review at {digest[:8]} is about a different file")
    if data.get("verdict") != "PASS":
        reasons.append(f"the reviewer did not pass this clip: {data.get('verdict')} "
                       f"({'; '.join(data.get('refusals') or [])[:200]})")
    when = data.get("recorded_at")
    if not when:
        reasons.append("the review has no timestamp -- cannot tell how old it is")
    else:
        from datetime import datetime, timezone
        try:
            age = (datetime.now(timezone.utc)
                   - datetime.fromisoformat(when)).total_seconds() / 3600
            if age > max_age_hours:
                reasons.append(f"the review is {age:.1f}h old (limit {max_age_hours:.0f}h); "
                               f"the file may have changed since it was watched")
        except ValueError:
            reasons.append(f"the review timestamp {when!r} cannot be read")
    return reasons


def check(kind: str, video: str | None = None, *, md5s=(), art_ledger=None, bed=None,
          bed_ledger=None, sid=None, narration=None, published=(),
          reviews_dir: str | None = None, images=()) -> tuple[bool, list[str]]:
    """Every rule at once. Empty reason list means the upload may go."""
    reasons: list[str] = []
    if video:
        reasons += resolution_problems(video, kind)
        reasons += review_problems(video, reviews_dir=reviews_dir)
    if art_ledger is not None:
        reasons += image_problems(list(md5s), art_ledger, sid, images)
    if bed_ledger is not None:
        reasons += music_problems(bed, bed_ledger, sid)
    if narration:
        reasons += script_problems(narration, list(published))
    return (not reasons), reasons


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=sorted(FOUR_K))
    ap.add_argument("--video", required=True)
    ap.add_argument("--sid", default=None)
    ap.add_argument("--art-ledger")
    ap.add_argument("--image", action="append", default=[], help="a scene file (repeatable)")
    ap.add_argument("--bed-ledger")
    ap.add_argument("--bed", help="the music bed file name")
    args = ap.parse_args()

    art = json.load(open(args.art_ledger, encoding="utf-8")) if args.art_ledger else None
    beds = json.load(open(args.bed_ledger, encoding="utf-8")) if args.bed_ledger else None
    ok, reasons = check(args.kind, args.video, md5s=[md5_of(p) for p in args.image],
                        art_ledger=art, bed=args.bed, bed_ledger=beds, sid=args.sid,
                        images=args.image)
    print(json.dumps({"verdict": "pass" if ok else "fail", "reasons": reasons}, indent=1,
                     ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
