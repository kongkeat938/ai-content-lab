#!/usr/bin/env python3
"""Turn a finished night-compilation release into a publish-manifest entry.

The gap this closes: the night rail built a verified 120-minute file, attached it
to a GitHub Release, and stopped. Making it live needed a hand-written entry in
content/ch2_publish.json, so the watch-hour lever sat idle between builds. This
writes that entry automatically, right after the release is created, so the
existing publish-batch job (which triggers on a manifest push) uploads it.

Idempotent: an existing key keeps its video_id and state; only the URLs, duration
and cover are refreshed. That means a weekly rebuild of the same content updates
the entry instead of duplicating it, and a re-run never re-uploads.

    python3 scripts/add_release_to_manifest.py \
        --tag night-abc123 --key night_theme_x \
        --content content/night_dharma_02 --minutes 120 \
        --title "ธรรมะก่อนนอน 120 นาที ..." --receipt work/night/receipt.json
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import time
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import af_playlist  # noqa: E402  (the one owner of the series-playlist id)
REPO = "kongkeat938/ai-content-lab"
NIGHT_TAGS = ["ธรรมะก่อนนอน", "ฟังธรรมะก่อนนอน", "เสียงธรรมะนอนหลับ", "ธรรมะผ่อนคลาย",
              "แก้โรคนอนไม่หลับ", "ลดความเครียด", "นั่งสมาธิก่อนนอน", "ปล่อยวาง",
              "ทำใจให้สงบ", "นอนหลับสบาย"]


def release_url(tag: str, asset: str) -> str:
    return f"https://github.com/{REPO}/releases/download/{tag}/{asset}"


def read_receipt(path: str) -> dict:
    """Prefer the local receipt (exact numbers); fall back to the .info.json the
    compilation writes beside the audio."""
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def duration_of(receipt: dict, content: str, minutes: float) -> float:
    ai = receipt.get("audio_info") or {}
    if ai.get("duration_sec"):
        return float(ai["duration_sec"])
    info = os.path.join(ROOT, "work", "night", "compilation.mp3.info.json")
    if os.path.exists(info):
        with open(info, encoding="utf-8") as fh:
            return float(json.load(fh).get("duration_sec", minutes * 60))
    return float(minutes * 60)


DEFAULT_IMAGE = "assets/images/img00_00.jpg"
UA = {"User-Agent": "AF-content-bot/1.0 (educational video; contact: af@example.invalid)"}


def cover_from_spec(spec_path: str, key: str) -> str:
    """Download the story's own first mural and use it as the cover.

    Measured 2026-12-14 on the live channel: nine videos carried the same stock
    photo, because no rail passed --image and cover_source() fell back to
    DEFAULT_IMAGE. A story episode always has its own picture, so use it.
    """
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    try:
        src = spec["sections"][0]["images"][0]["url"]
    except (KeyError, IndexError):
        return ""
    out = os.path.join(ROOT, "work", "covers", f"{key}.jpg")
    if os.path.exists(out) and os.path.getsize(out) > 20000:
        return out
    os.makedirs(os.path.dirname(out), exist_ok=True)
    # Ask for a listed thumbnail size, not the 5-8 MB original: measured 2026-12-23,
    # upload.wikimedia.org answers shared runner IPs with 429 and names this as the
    # remedy. Then back off, because a transient 429 killed a whole PCSEV build
    # (measured 2026-12-27: HTTP 429 straight out of urlopen, no second attempt).
    import af_longform_build as afb
    url = afb.thumb_url(src)
    delay = 5.0
    last = ""
    for attempt in range(1, 5):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r, open(out, "wb") as fh:
                fh.write(r.read())
            return out
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
            wait = float(e.headers.get("Retry-After") or delay)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = str(e)[:80]
            wait = delay
        if attempt == 4:
            break
        print(f"  cover: {last} on {url} — retrying in {wait:.0f}s", flush=True)
        time.sleep(wait)
        delay = min(delay * 2, 60)
    # No cover is not a dead build: the caller keeps the video's existing thumbnail
    # and logs the skip, which is louder than shipping a stock photo as a cover.
    print(f"  cover not fetched ({last}); keeping the current thumbnail")
    return ""


def story_cover(key: str, title: str, image: str, cover_dir: str) -> str:
    """A thumbnail that reads at 168x94: the mural, a dark band, two short lines."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    out = os.path.join(ROOT, cover_dir, f"{key}.jpg")
    try:
        src = Image.open(image).convert("RGB")
    except (OSError, ValueError) as exc:
        print(f"  cover not built ({exc})")
        return ""
    w, h = src.size
    want = 16 / 9
    if w / h > want:
        nw = int(h * want)
        src = src.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w / want)
        src = src.crop((0, 0, w, nh))
    src = src.resize((1280, 720), Image.LANCZOS)

    band = Image.new("L", (1280, 720), 0)
    bd = ImageDraw.Draw(band)
    # The mural's bottom is often pale stone, and white text on pale stone is unreadable
    # at 168x94 (measured on the ramakien_05 cover: the title vanished into the paving).
    # The band is now near-opaque under the words and fades upward into the picture.
    for i in range(300):
        bd.rectangle([0, 720 - 300 + i, 1280, 720 - 300 + i + 1],
                     fill=int(238 * (i / 300) ** 0.75))
    src = Image.composite(Image.new("RGB", (1280, 720), (8, 8, 10)), src,
                          band.filter(ImageFilter.GaussianBlur(6)))

    d = ImageDraw.Draw(src)
    font_dir = os.path.join(ROOT, "assets", "fonts")
    size = 92
    while size > 46:
        f = ImageFont.truetype(os.path.join(font_dir, "Kanit-Bold.ttf"), size)
        words, lines, cur = title.split(), [], ""
        for wd in words:
            trial = (cur + " " + wd).strip()
            if d.textlength(trial, font=f) <= 1160:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        if len(lines) <= 2 and all(d.textlength(l, font=f) <= 1160 for l in lines):
            break
        size -= 6
    f = ImageFont.truetype(os.path.join(font_dir, "Kanit-Bold.ttf"), size)
    y = 720 - 40 - len(lines) * int(size * 1.22)
    stroke = max(2, size // 22)
    for line in lines:
        d.text((60, y), line, font=f, fill=(255, 255, 255),
               stroke_width=stroke, stroke_fill=(0, 0, 0))
        y += int(size * 1.22)
    tag = "จิตรกรรมวัดพระแก้ว"
    tf = ImageFont.truetype(os.path.join(font_dir, "Prompt-SemiBold.ttf"), 30)
    tw = d.textlength(tag, font=tf)
    d.rectangle([40, 36, 40 + tw + 36, 36 + 52], fill=(0, 0, 0))
    d.text((58, 48), tag, font=tf, fill=(255, 214, 102))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    src.save(out, quality=90)
    return os.path.relpath(out, ROOT)


def legacy_cover(key: str, title: str, cover_dir: str) -> str:
    """A distinct cover for an entry that has no art of its own.

    Nine retired science-era videos shared one stock photo (measured 2026-12-15): the rail
    never passed --image. Those content dirs hold text only, so the only honest way to stop
    them looking identical is art generated from the key itself -- a hue per key, the title
    on top, nothing that claims a picture the video does not have.
    """
    import colorsys
    import hashlib

    from PIL import Image, ImageDraw, ImageFont

    out = os.path.join(ROOT, cover_dir, f"{key}.jpg")
    seed = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
    hue = (seed * 0.61803398875) % 1.0  # golden-ratio spread, not a cluster
    top = tuple(int(c * 255) for c in colorsys.hls_to_rgb(hue, 0.16, 0.55))
    bottom = tuple(int(c * 255) for c in colorsys.hls_to_rgb((hue + 0.08) % 1.0, 0.06, 0.7))
    img = Image.new("RGB", (1280, 720))
    px = img.load()
    for y in range(720):
        t = y / 719
        row = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        for x in range(1280):
            px[x, y] = row
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(-720, 1280, 46):
        d.line([(i, 720), (i + 720, 0)], fill=(255, 255, 255, 12), width=2)
    d.ellipse([880, -180, 1500, 320], fill=(255, 255, 255, 10))

    font_dir = os.path.join(ROOT, "assets", "fonts")
    size = 88
    while size > 44:
        f = ImageFont.truetype(os.path.join(font_dir, "Kanit-Bold.ttf"), size)
        lines, cur = [], ""
        for wd in title.split():
            trial = (cur + " " + wd).strip()
            if d.textlength(trial, font=f) <= 1100:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        if len(lines) <= 3 and all(d.textlength(l, font=f) <= 1100 for l in lines):
            break
        size -= 6
    f = ImageFont.truetype(os.path.join(font_dir, "Kanit-Bold.ttf"), size)
    total = len(lines) * int(size * 1.2)
    y = (720 - total) // 2
    for line in lines:
        w = d.textlength(line, font=f)
        d.text(((1280 - w) / 2 + 3, y + 3), line, font=f, fill=(0, 0, 0))
        d.text(((1280 - w) / 2, y), line, font=f, fill=(255, 255, 255))
        y += int(size * 1.2)
    d.rectangle([(1280 - 260) // 2, y + 16, (1280 + 260) // 2, y + 22], fill=(255, 196, 80, 220))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out, quality=90)
    return os.path.relpath(out, ROOT)


def cover_source(image: str) -> str:
    """The picture a cover is built on.

    Measured 2026-12-05: the rails never passed --image, so every long-form cover
    in the channel was built on the one stock photo in assets/images and the
    covers looked identical. The build already generates its own art per content
    set (work/night/source.jpg, seeded by the set's name), so prefer it.
    """
    for cand in (image, os.path.join("work", "night", "source.jpg"), DEFAULT_IMAGE):
        if not cand:
            continue
        path = cand if os.path.isabs(cand) else os.path.join(ROOT, cand)
        if os.path.exists(path):
            return path
    return ""


COVER_TEXT_MAX = 34
COVER_LUMA_FLOOR = 45


def cover_line(title: str) -> str:
    """The words a cover carries: the hook, not the whole title.

    Measured 2026-12-15 on the live channel: a 1280x720 cover held the full 80-character
    title in three small lines -- unreadable at phone size -- and the newest cover sat on
    a near-black frame, so the thumbnail was a dark rectangle with tiny text.
    """
    parts = [p.strip() for p in title.split("\u00b7") if p.strip()]
    parts = [p for p in parts if not re.fullmatch(r"\u0e09\u0e1a\u0e31\u0e1a\u0e17\u0e35\u0e48 \d+", p)]
    hook = " \u00b7 ".join(parts[1:]) if len(parts) > 1 else ""
    if len(hook) < 10:
        # An edition number is not a hook, and a bare benefit is too thin to stand alone.
        hook = " \u00b7 ".join(parts) if parts else title
    if len(hook) > COVER_TEXT_MAX:
        cut = hook[:COVER_TEXT_MAX]
        if " " in cut:
            cut = cut[:cut.rindex(" ")]
        hook = cut if len(cut) >= 12 else hook[:COVER_TEXT_MAX]
    return hook.strip(" \u00b7")


def ensure_legible(im, floor: float = COVER_LUMA_FLOOR):
    """A cover nobody can see is not a cover: lift a too-dark frame to the floor."""
    from PIL import Image, ImageEnhance, ImageStat
    mean = ImageStat.Stat(im.convert("L")).mean[0]
    if mean >= floor:
        return im, mean
    # Solve for the gain instead of guessing: the poster's own vignette and scrim pull
    # a lifted frame back down (measured: gain 3.4 on a mean-10 frame reached only 33).
    lifted, gain = im, 1.0
    for _ in range(3):
        gain *= min(4.0, (floor / max(mean, 1.0)) * 1.25)
        lifted = ImageEnhance.Brightness(im).enhance(gain)
        mean = ImageStat.Stat(lifted.convert("L")).mean[0]
        if mean >= floor:
            break
    return lifted, mean


def make_cover(key: str, title: str, image: str, cover_dir: str) -> str:
    """Build a 1280x720 cover from a poster image so the upload has a real
    thumbnail. Best-effort: a missing Pillow is not fatal."""
    out = os.path.join(ROOT, cover_dir, f"{key}.jpg")
    image = cover_source(image)
    if not image:
        print("  cover not built (no source image)")
        return ""
    try:
        from PIL import Image
        os.makedirs(os.path.dirname(out), exist_ok=True)
        sys.path.insert(0, HERE)
        import make_poster  # noqa: E402
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            big = os.path.join(tmp, "big.jpg")
            make_poster.build(image, big, cover_line(title), "", 6, "", "")
            cover = Image.open(big).convert("RGB").resize((1280, 720), Image.LANCZOS)
            cover, luma = ensure_legible(cover)
            if luma < COVER_LUMA_FLOOR:
                print(f"  WARNING: cover stays dark (mean luma {luma:.0f})")
            cover.save(out, quality=88)
        return os.path.relpath(out, ROOT)
    except Exception as exc:  # noqa: BLE001
        print(f"  cover not built ({exc}); the upload will use the channel default")
        return ""


QUESTION_PREFIXES = ("เคยสงสัยไหมว่าทำไม", "เคยสงสัยไหมว่า", "เคยสงสัยไหม")


def _topic_from_text(path: str) -> str:
    """The Thai subject of one piece: its opening question without the lead-in.

    Descriptions used to print the file slug (bread_stale_fridge), which a Thai
    viewer cannot read or search and which looks broken on a Thai channel page.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                for pre in QUESTION_PREFIXES:
                    if line.startswith(pre):
                        return line[len(pre):].strip(" ?؟.…")
    except OSError:
        pass
    return ""


def _piece_label(path: str) -> str:
    """A Thai label for one piece: its own first line, else the topic, else the slug.

    Measured 2026-12-19 on the live r199 description: the pieces are named
    `01_open.txt`..`08_metta.txt` and open with a sentence rather than a question,
    so `_topic_from_text` found nothing and the description shipped
    "บทที่ผ่านมา: open · body · breath · letgo · forgive · gratitude" to a Thai
    audience -- English slugs on a Thai channel page, unreadable and unsearchable.
    """
    topic = _topic_from_text(path)
    if topic:
        return topic[:60]
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if len(line) >= 4 and not line.startswith("#"):
                    return line[:60]
    except OSError:
        pass
    return re.sub(r"^\d+_", "", os.path.basename(path)[:-4]).replace("_", " ")


def _piece_candidates(path: str) -> list:
    out = []
    topic = _topic_from_text(path)
    if topic:
        out.append(topic[:60])
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if len(line) >= 4 and not line.startswith("#"):
                    out.append(line[:60])
    except OSError:
        pass
    out.append(re.sub(r"^\d+_", "", os.path.basename(path)[:-4]).replace("_", " "))
    return out


def topic_names(content: str) -> list:
    """One label per piece, never the same label twice.

    Every piece in a night set opens with the same transition ("ต่อจากลมหายใจเมื่อครู่"),
    so taking the first line verbatim produced eight identical chapter names. The
    first candidate line no earlier piece used wins.
    """
    names = []
    if os.path.isdir(content):
        for f in sorted(os.listdir(content)):
            if not f.endswith(".txt"):
                continue
            cands = _piece_candidates(os.path.join(content, f))
            names.append(next((c for c in cands if c not in names), cands[-1]))
    return names


def topics_line(content: str, limit: int = 6) -> str:
    names = topic_names(content)
    head = " · ".join(names[:limit])
    extra = len(names) - limit
    return head + (f" · และอีก {extra} เรื่องในคลิป" if extra > 0 else "")


def description_for(title: str, minutes: int, content: str) -> str:
    topics = topics_line(content)
    # YouTube builds clickable chapters only from lines that start with a timestamp.
    # The offsets come from the per-piece voice files when they are committed; a set
    # that has none keeps the plain summary line instead of guessing at times.
    names = topic_names(content)
    chapters = ""
    offsets = _chapter_offsets(content, len(names))
    if offsets and len(names) >= 3 and all(b - a >= 10 for a, b in zip(offsets, offsets[1:])):
        chapters = ("ตอนในคลิปนี้:\n"
                    + "\n".join(f"{_mmss(t)} {n}" for t, n in zip(offsets, names)) + "\n\n")
    return (f"{chapters}"
            f"ฟังเสียงบรรยายธรรมะก่อนนอน {minutes} นาที ช่วยกล่อมจิตใจให้สงบ "
            f"ปล่อยวางเรื่องกังวลและความเครียดสะสมทั้งวัน เหมาะกับคนที่นอนไม่หลับและคิดมากตอนกลางคืน\n\n"
            f"เปิดทิ้งไว้ได้ทั้งคืน ไม่ต้องเพ่ง ไม่ต้องตั้งใจ แค่หลับตาฟังเสียงเบา ๆ ไปพร้อมลมหายใจ\n\n"
            f"ฟังต่อเป็นชุด หลับยาวทั้งคืน: https://www.youtube.com/playlist?list=PLBpZCGnd7Q5Y\n\n"
            f"บทที่ผ่านมา: {topics}\n\n"
            f"ฝากกดติดตามช่อง ธรรมะข้างหมอน — ธรรมะก่อนนอน เพื่อรับคลิปกล่อมใจทุกคืน ขอให้คืนนี้เป็นคืนที่ใจได้พัก\n\n"
            f"— ช่องพี่น้อง —\nPCSEV — เกร็ดน่ารู้และวิทยาศาสตร์ในชีวิตประจำวัน\n"
            f"https://www.youtube.com/channel/UC7gCIu4G_7QCEJ8hJ-34zoQ")


def _mmss(sec: float) -> str:
    return "%02d:%02d" % (int(sec) // 60, int(sec) % 60)


def _chapter_offsets(content: str, n: int) -> list[float]:
    """Start of each section, summed from the committed voice files ([] if absent)."""
    audio = os.path.join(content, "audio")
    files = sorted(glob.glob(os.path.join(audio, "v*.mp3")))
    if len(files) != n or not n:
        return []
    out, t = [], 0.0
    for f in files:
        out.append(t)
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", f], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL)
        try:
            t += float(r.stdout.strip())
        except ValueError:
            return []
    return out


def story_description(title: str, minutes: int, content: str) -> str:
    """The mural-story shape: the description must describe the story, not a lesson.

    The reviewer is handed the title plus this text as what the clip is supposed to be
    (publish_batch line 571). The science template made it refuse a mural story for not
    being "หลักการวิทยาศาสตร์และการทดลองที่บ้าน" (run 49369821458).
    """
    spec = spec_path = os.path.join(content, "spec.json")
    caps = []
    if os.path.exists(spec):
        with open(spec, encoding="utf-8") as fh:
            caps = [s.get("caption", "") for s in json.load(fh).get("sections", [])
                    if s.get("caption")]
    # YouTube only builds clickable chapters from lines that start with a timestamp,
    # so the numbered list it used to write was plain text: no chapters, no key moments,
    # nothing a viewer could jump to. The voice files are committed next to the spec,
    # so the offsets are the same ones the build measured.
    offsets = _chapter_offsets(content, len(caps))
    if offsets:
        chapters = "\n".join(f"{_mmss(t)} {c}" for t, c in zip(offsets, caps))
    else:
        chapters = "\n".join(f"{i}. {c}" for i, c in enumerate(caps, 1))
    credits = ""
    if spec_path and os.path.exists(spec_path):
        import attribution
        credits = "\n\n" + attribution.credits_block(spec_path, max_chars=3600)
    # The series playlist is the watch-hours funnel: autoplay chains one episode
    # into the next. It is written by af_playlist.py, so a description can only
    # link a list that the videos are actually in.
    series = af_playlist.series_id(af_playlist.load_json(af_playlist.LEDGER, {}))
    funnel = (f"ฟังต่อเป็นชุด เรียงตามลำดับเรื่อง: "
              f"https://www.youtube.com/playlist?list={series}\n\n" if series else "")
    text = (f"{title}\n\n"
            f"เล่าเรื่องจากจิตรกรรมฝาผนังไทย {minutes} นาที — ทุกภาพคือภาพเขียนจริงบนผนัง "
            f"ที่ยังมีให้ดูอยู่ทุกวันนี้ ทุกตอนอ้างถึงตัวบทเรื่องและตำแหน่งของภาพ ไม่แต่งเติมเหตุการณ์ "
            f"ที่ไม่มีในภาพ\n\n"
            f"ลำดับเรื่องในคลิปนี้:\n{chapters}\n\n"
            f"ภาพทุกภาพมีสัญญาอนุญาตเปิดเผย (CC0 / CC BY) และระบุผู้สร้างไว้ในรายการเครดิตด้านล่าง\n"
            f"เสียงบรรยายสร้างด้วยระบบสังเคราะห์เสียง (TTS) — ภาพทุกภาพเป็นภาพเขียนจริงบนผนัง "
            f"ไม่ได้สร้างขึ้นด้วย AI\n"
            f"{funnel}"
            f"ฝากกดติดตามช่อง PCSEV เพื่อรับเรื่องเล่าจากจิตรกรรมเรื่องใหม่ทุกสัปดาห์\n\n"
            f"— ช่องพี่น้อง —\nธรรมะข้างหมอน — ธรรมะก่อนนอน\n"
            f"https://www.youtube.com/channel/UCM3QO5L_pmj34n1JVlbhh-w{credits}")
    # YouTube answers HTTP 400 invalidDescription for any '<' or '>' in the snippet, and
    # the credits come from scraped Commons fields, so the upload gets a guarantee here
    # rather than whatever the scraper left behind (ramakien_10, 2026-12-22).
    return re.sub(r"[<>]", "", text)


STORY_TAGS = ["จิตรกรรมฝาผนัง", "รามเกียรติ์", "วัดพระแก้ว", "ศิลปะไทย", "เรื่องเล่าไทย",
              "ตำนาน", "วรรณคดีไทย", "ประวัติศาสตร์ไทย", "ฟังเพลิน", "Thai mural", "Ramakien"]


def knowledge_description(title: str, minutes: int, content: str) -> str:
    topics = topics_line(content)
    return (f"รวมบทเรียนแก้ปัญหาด้วยหลักการที่พิสูจน์ได้ {minutes} นาที — ทุกเรื่องเริ่มจากคำถามจริง "
            f"อธิบายด้วยหลักการทางวิทยาศาสตร์ แล้วให้วิธีทดลองง่าย ๆ ที่บ้านเพื่อตรวจสอบด้วยตัวเอง\n\n"
            f"ไม่ต้องเชื่อเพราะเราบอก — ทำตามแล้วเห็นหลักฐานเองได้ ทุกตอนปิดท้ายด้วยข้อจำกัดและสิ่งที่ยังไม่รู้\n\n"
            f"ฟังต่อเป็นชุด ความรู้ไม่มีวันจบ: https://www.youtube.com/playlist?list=PLU4aztRNvt28\n\n"
            f"ตอนในคลิปนี้: {topics}\n\n"
            f"ฝากกดติดตามช่อง PCSEV เพื่อรับบทเรียนใหม่ทุกสัปดาห์\n\n"
            f"ชุดอ่านฟรี 12 เรื่องในคลิปนี้ (เปิดบนมือถือ พิมพ์เป็น PDF ได้):\n"
            f"https://github.com/farmmer938-lgtm/autonomous-zero-baht/releases/download/workbook-2026-12/pcsev-workbook-12-2026-12.zip\n"
            f"อยากได้วิดีโอ 4K ภาษาไทยแบบนี้กับเรื่องของคุณ: "
            f"https://farmmer938-lgtm.github.io/autonomous-zero-baht/service-4k.html\n\n"
            f"— ช่องพี่น้อง —\nธรรมะข้างหมอน — ธรรมะก่อนนอน\n"
            f"https://www.youtube.com/channel/UCM3QO5L_pmj34n1JVlbhh-w")


def philosophy_description(title: str, minutes: int, content: str) -> str:
    topics = topics_line(content)
    return (f"รวมข้อคิดและปรัชญาชีวิตสำหรับคนวัยทำงาน {minutes} นาที "
            f"ฟังเพลิน ๆ ช่วยให้ใจสงบ ได้มุมมองใหม่กับเรื่องที่แบกมาทั้งวัน\n\n"
            f"เปิดฟังได้ทุกเวลา ทั้งตอนพัก ตอนขับรถ หรือก่อนนอน "
            f"ไม่ต้องเพ่ง ไม่ต้องตั้งใจ แค่ฟังเสียงนุ่ม ๆ ไปเรื่อย ๆ\n\n"
            f"ฟังต่อเป็นชุด ข้อคิดดี ๆ ทั้งวัน: https://www.youtube.com/playlist?list=PLXEV3B3DcgsU\n\n"
            f"ตอนในคลิปนี้: {topics}\n\n"
            f"ฝากกดติดตามช่อง ตาต้า GenX — ปรัชญาชีวิต เพื่อรับข้อคิดใหม่ ๆ ที่ช่วยให้ใจเบาลง\n\n"
            f"— ช่องพี่น้อง —\nธรรมะข้างหมอน — ธรรมะก่อนนอน\n"
            f"https://www.youtube.com/channel/UCM3QO5L_pmj34n1JVlbhh-w")


# Per-channel publish shape: tags, category, description builder, cover directory,
# and the long-form playlist a Short funnels to. Writing `playlist` here is what
# actually closes the funnel: publish_batch inserts the uploaded video into it, so
# the Shorts' tail link lands on a playlist that holds the video.
CHANNELS = {
    "dharma": {
        "tags": NIGHT_TAGS, "category_id": 22, "cover_dir": "assets/branding/farmmer/thumbs",
        "desc": description_for, "playlist": "PLBpZCGnd7Q5Y",
    },
    "genx": {
        "tags": ["ปรัชญาชีวิต", "ข้อคิดชีวิต", "แง่คิด", "กำลังใจ", "คนวัยทำงาน",
                 "ปล่อยวาง", "ความสุข", "รักตัวเอง", "คิดมาก", "จิตสงบ",
                 "ฟังเพลิน", "GenX", "ให้กำลังใจตัวเอง"],
        "category_id": 22, "cover_dir": "assets/branding/genx/thumbs",
        "desc": philosophy_description, "playlist": "PLXEV3B3DcgsU",
    },
    "kongkeat": {
        "tags": ["เกร็ดความรู้", "ความรู้รอบตัว", "วิทยาศาสตร์", "เรื่องน่ารู้", "ทำไม",
                 "สาระน่ารู้", "ความรู้ทั่วไป", "คำถามคาใจ", "เกร็ดความรู้วิทยาศาสตร์",
                 "ฟังเพลิน"],
        "category_id": 27, "cover_dir": "assets/branding/thumbs",
        "desc": knowledge_description, "playlist": "PLU4aztRNvt28",
    },
}


def apply_qa_gate(entry: dict, receipt: dict, fix=None) -> None:
    """Grade a finished build and set entry['state'] from the verdict.

    A blocked build is recorded but never uploaded (publish_batch skips
    state=blocked). Two guards, both learned the hard way (2026-11-09):

    * an EMPTY receipt means the build was skipped, not that the video is bad.
      grade({}) returns blocked (verdict is None) -- a false veto that stranded a
      verified video -- so with no receipt the state is left untouched.
    * a passing (re)grade must clear an earlier veto, or a fixed build stays
      blocked forever because the manifest hit still carries state=blocked.

    `fix` is the seam a vetoed build is handed to (K, 2026-11-18). It defaults to
    the real Gemini hand-off, but a caller that must stay offline and write nothing
    -- a test -- injects its own. Without this seam a hermetic test that exercises a
    veto reached the live network and wrote a fix artifact into the working tree
    (measured 2026-11-18).
    """
    if not receipt:
        print("  no receipt here (build was skipped); leaving the state unchanged")
        return
    try:
        sys.path.insert(0, HERE)
        import qa_gate  # noqa: E402
        qa = qa_gate.grade(receipt)
    except Exception as exc:  # noqa: BLE001 - a missing gate must not block the rail
        print(f"  QA gate skipped ({exc})")
        return
    entry["qa"] = qa
    if entry.get("video_id"):
        # An already-live video is never un-published by a re-grade. The only way
        # to re-upload a key is --forget, which clears the video_id first. Without
        # this, a rebuild of a published key (e.g. a fade-in fix changing the
        # fingerprint) reset a live entry to ready -- measured 2026-11-12:
        # night_auto_202646 flipped published -> ready beside its live video_id.
        print(f"  QA grade {qa['grade']} -- already live; state kept")
        return
    if qa["blocked"]:
        entry["state"] = "blocked"
        print(f"  QA VETO (grade {qa['grade']}): " + "; ".join(qa["reasons"]))
        if fix:
            fix(entry, qa["reasons"])
        return
    entry["state"] = "ready"
    print(f"  QA grade {qa['grade']} -- publishable")


SERIES = " \u00b7 \u0e09\u0e1a\u0e31\u0e1a\u0e17\u0e35\u0e48 "

# A title that only differs by an edition number is one title (measured 2026-12-15:
# five live dharma long-forms shared 76 of 80 characters, "ฉบับที่ 2/3/4/5/7", and the
# newest earned 9 views where the first earned 186). The middle of the title now comes
# from the set's own opening line, so every build carries its own hook.
TITLE_BRANDS = {
    "dharma": ("ธรรมะก่อนนอน", "หลับลึกถึงเช้า"),
    "genx": ("ข้อคิดชีวิต", "ใจเบาลง"),
    "kongkeat": ("เกร็ดความรู้", "รู้ไว้ใช้ได้จริง"),
}
TITLE_MAX = 95
THEME_MAX = 34


def theme_from_content(content: str) -> str:
    """The set's opening line, cut to a title-sized hook.

    The night sets open with an instruction the viewer can follow tonight
    ("ดึงลมหายใจเข้าลึกที่สุดในตอนนี้"), which is the shape that measured best for
    dharma (an actionable hook ran 3-5x a restating-the-problem one).
    """
    if not os.path.isdir(content):
        return ""
    # A night set is numbered 01_open.txt, 02_body.txt ... Anything else is not a set:
    # passed the repo root, this function once returned the first line of requirements.txt.
    files = sorted(f for f in os.listdir(content)
                   if f.endswith(".txt") and re.match(r"\d\d_", f))
    if not files:
        return ""
    files.sort(key=lambda f: (not f.startswith("01"), f))
    for name in files[:3]:
        try:
            with open(os.path.join(content, name), encoding="utf-8") as fh:
                text = fh.read().strip()
        except OSError:
            continue
        line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
        line = re.split(r"[.\n?!]", line)[0].strip(" \u00b7\u2013-,;:")
        if len(line) >= 8:
            return line[:THEME_MAX].strip()
    return ""


GENERIC_TAILS = {
    "dharma": "หลับลึกถึงเช้า ปล่อยวางความเครียดทั้งวัน จิตสงบ",
    "genx": "ฟังแล้วใจเบาลง ปล่อยวางความเหนื่อยล้า",
    "kongkeat": "",
}


def is_generic_title(channel: str, title: str) -> bool:
    """True when the title is the rail's default sentence, not a real title.

    A build that started before the title fix still passes the old default, and its
    job runs `git pull` before queueing -- so recognising the default here gives that
    build its own hook without re-running four hours of 4K render.
    """
    tail = GENERIC_TAILS.get(channel)
    base = title.split(SERIES)[0].strip()
    return bool(tail) and base.endswith(tail)


def distinct_title(channel: str, minutes: int, content: str) -> str:
    """Brand + length + this set's hook + the benefit. Falls back to brand + benefit."""
    brand, benefit = TITLE_BRANDS.get(channel, ("", ""))
    head = f"{brand} {minutes} นาที".strip()
    theme = theme_from_content(content)
    parts = [p for p in (head, theme, benefit) if p]
    title = " · ".join(parts)
    if len(title) > TITLE_MAX:
        title = f"{head} · {theme}"[:TITLE_MAX].strip(" ·")
    return title or head




def unique_title(title: str, vids: list) -> str:
    """One live title = one video: never queue a title the manifest already uses.

    Measured 2026-11-28: the rail's default title was a constant, so every build
    queued the same words however different its scripts were, and YouTube got
    duplicates. A rebuild of a content dir also keeps its key, so this suffix is
    the only thing that can tell two uploads of one set apart.
    """
    # A blocked entry never reaches YouTube, so it does not take a title. Counting it did:
    # the ramakien_05 rebuild of 2026-12-15 was queued as "ฉบับที่ 9" for one refused sibling
    # and eight numbers other videos already owned -- a suffix no viewer should ever read.
    taken = {v.get("title", "") for v in vids if v.get("state") != "blocked"}
    used = {int(m) for t in {v.get("title", "") for v in vids}
            for m in re.findall(r"\u0e09\u0e1a\u0e31\u0e1a\u0e17\u0e35\u0e48 (\d+)", t)}
    base = title.split(SERIES)[0]
    if title not in taken and (SERIES not in title or int(title.rsplit(SERIES, 1)[1]) not in used):
        return title
    # The edition number belongs to the channel, not to one base sentence: measured
    # 2026-12-14, a 60-min title and a 90-min title each started at "ฉบับที่ 2" and the
    # channel would have carried two editions with the same number.
    n = 2
    while n in used:
        n += 1
    return f"{base}{SERIES}{n}"


def next_free_key(base: str, vids: list) -> str:
    """A key for a rebuild that is a different file -- it is a different video."""
    n = 2
    while any(v.get("key") == f"{base}_r{n}" for v in vids):
        n += 1
    return f"{base}_r{n}"


def queue_entry(vids: list, entry: dict, receipt: dict) -> str:
    """Merge the freshly built entry into the manifest; return added|updated.

    Ordering matters: apply_qa_gate() must run BEFORE this, so a passing (re)grade
    clears an earlier veto. A prior hit's state and qa are copied into the entry
    when it cannot be re-graded -- a skipped build with no receipt -- AND whenever
    the key is already live, so a rebuild never un-publishes a video. Otherwise the
    fresh verdict wins. Getting the first part backwards shipped state=blocked with
    qa=null over a fresh grade B (measured 2026-11-09), because the gate then edited
    an entry no longer in the manifest.
    """
    hit = next((v for v in vids if v.get("key") == entry["key"]), None)
    if not hit:
        vids.append(entry)
        return "added"
    live = "video_id" in hit
    if live:
        old_s, new_s = hit.get("duration_sec"), entry.get("duration_sec")
        if old_s and new_s and abs(new_s - old_s) > 2:
            # Measured 2026-12-02: a 98.9-minute rebuild of night_dharma_01 -- live
            # since 2026-11-08 as a 30-minute file -- kept the key, so the uploader
            # saw the old video_id, skipped the upload ("already live QbVcMb8-DlI"),
            # and the manifest described a video that did not exist. A rebuild that
            # is a different file is a different video and needs its own key.
            entry["key"] = next_free_key(hit["key"], vids)
            vids.append(entry)
            print(f"  rebuilt into {entry['key']}: {new_s/60:.1f} min vs the live "
                  f"{old_s/60:.1f} min -- a new video, not a re-render")
            return "added"
        entry["video_id"] = hit["video_id"]
    # A live video is never un-published by a rebuild of its key: the recorded
    # state wins so a fresh entry cannot downgrade published -> ready (measured
    # 2026-11-12: a rebuilt night_auto_202646 was flipped to ready beside its live
    # video_id). With no receipt (a skipped build) the state and qa are preserved
    # for the same reason.
    if live or not receipt:
        entry["state"] = hit.get("state", entry.get("state", "ready"))
        if not receipt and "qa" in hit:
            entry["qa"] = hit["qa"]
    hit.update(entry)
    return "updated"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=os.path.join(ROOT, "content", "ch2_publish.json"))
    ap.add_argument("--channel", default="dharma", choices=list(CHANNELS))
    ap.add_argument("--tag", required=True, help="the release tag holding video.mp4")
    ap.add_argument("--key", required=True, help="manifest key, e.g. night_theme_x")
    ap.add_argument("--content", required=True, help="content dir, for the description")
    ap.add_argument("--minutes", type=int, default=120)
    ap.add_argument("--title", default="",
                    help="blank + --theme-from-content = a title built from the content set")
    ap.add_argument("--theme-from-content", action="store_true",
                    help="put the set's own opening line in the title (one title per video)")
    ap.add_argument("--receipt", default="")
    ap.add_argument("--image", default="assets/images/img00_00.jpg")
    ap.add_argument("--privacy", default="public", choices=["private", "unlisted", "public"])
    ap.add_argument("--not-before", default="", help="ISO time to hold the upload until")
    args = ap.parse_args()

    cfg = CHANNELS[args.channel]
    with open(args.manifest, encoding="utf-8") as fh:
        man = json.load(fh)
    vids = man.setdefault("videos", [])

    receipt = read_receipt(args.receipt)
    wanted = args.title
    if args.theme_from_content or is_generic_title(args.channel, args.title):
        wanted = distinct_title(args.channel, args.minutes, args.content)
    if not wanted:
        raise SystemExit("--title is empty and --theme-from-content was not given")
    title = unique_title(wanted, vids)
    if title != wanted:
        print(f"title already used, queued as {title!r}")
    # The description states a length, so it must use the measured one when a receipt
    # exists -- the target minutes are only a request (2026-12-07: 12 pieces came out
    # ~37 min while the target was 30, and the text said 30).
    duration_sec = duration_of(receipt, args.content, args.minutes)
    shown_min = max(1, int(round(duration_sec / 60)))
    # A title that names a length must name the measured one, not the target
    # (2026-12-16: "90 นาที" would have gone onto a 12 minute file once the
    # repeated narration was removed).
    sys.path.insert(0, HERE)
    import title_truth  # noqa: E402
    title = title_truth.align(title, max(1, int(duration_sec // 60)))
    spec_path = os.path.join(args.content, "spec.json")
    is_story = os.path.exists(spec_path)
    cover_image = args.image
    if is_story:
        cover_image = cover_from_spec(spec_path, args.key) or args.image
    entry = {
        "key": args.key,
        "state": "ready",
        "content": args.content,
        "video_url": release_url(args.tag, "video.mp4"),
        "audio_url": release_url(args.tag, "compilation.mp3"),
        "thumbnail": (story_cover if is_story else make_cover)(
            args.key, title, cover_image, cfg["cover_dir"]),
        "duration_sec": round(duration_sec, 1),
        "title": title,
        "description": (story_description if is_story else cfg["desc"])(
            title, shown_min, args.content),
        "tags": STORY_TAGS if is_story else cfg["tags"],
        "category_id": cfg["category_id"],
        "privacy": args.privacy,
    }
    if is_story:
        # A mural episode belongs in the series playlist, not the retired science
        # list the channel config still carries (measured 2026-12-22: all eight
        # live episodes were pointed at PLU4aztRNvt28).
        entry["playlist"] = af_playlist.series_id(
            af_playlist.load_json(af_playlist.LEDGER, {})) or cfg.get("playlist", "")
    elif cfg.get("playlist"):
        entry["playlist"] = cfg["playlist"]
    if not entry.get("playlist"):
        entry.pop("playlist", None)
    if args.not_before:
        entry["not_before"] = args.not_before

    apply_qa_gate(entry, receipt)
    action = queue_entry(vids, entry, receipt)

    with open(args.manifest, "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=2)
    live = entry.get("video_id", "")
    print(f"{action} {args.key} in {os.path.relpath(args.manifest, ROOT)} "
          f"({entry['duration_sec']}s, privacy={entry['privacy']}"
          f"{', already live ' + live if live else ''})")
    print(f"  created {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
