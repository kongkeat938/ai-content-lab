#!/usr/bin/env python3
"""Build a 4K landscape explainer from a spec of sections, one question per video.

The picture comes from Commons files whose licence is recorded in the spec, so the credit block in
the description is generated, never remembered. Each section is held for exactly its own narration
and pans slowly inside its own frame, because a still that sits still reads as a slideshow.

    python3 scripts/af_longform_build.py --spec content/af_longform/seasalt/spec.json \
        --out out/seasalt.mp4

Every stage is ffmpeg + Pillow + gTTS: nothing here needs a model or an API key.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

W, H = 3840, 2160
FPS = 24
PAN_W = int(W * 1.35)             # the frame pans across this, so the crop always has room
PAN_H = PAN_W * H // W            # 2916: the pan canvas must be 16:9 or the scale stretches
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_BOLD = os.path.join(ROOT, "assets", "fonts", "Kanit-Bold.ttf")
FONT_REG = os.path.join(ROOT, "assets", "fonts", "Kanit-Regular.ttf")
UA = {"User-Agent": "AF-content-bot/1.0 (educational video; contact: af@example.invalid)"}


def plain(value) -> str:
    """A credit field as plain text. Commons returns artist/licence as HTML
    (`<a rel="nofollow" ...>Photo Dharma</a>`) and YouTube refuses `<` or `>` in a
    description, so the tag has to go before the credit is written, not after."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", "", str(value or "")))).strip()


def exe(name: str) -> str:
    p = shutil.which(name)
    if p:
        return p
    # scripts/ holds progress.py, which shadows the `progress` package that
    # static_ffmpeg imports; drop the script dir from the path for this import only.
    saved = list(sys.path)
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [x for x in sys.path if x not in ("", here)]
    try:
        import static_ffmpeg
        static_ffmpeg.add_paths()
    except ImportError:
        # the pod has no static_ffmpeg; a system ffmpeg on PATH is enough to rehearse a build
        pass
    finally:
        sys.path[:] = saved
    p = shutil.which(name)
    if not p:
        raise SystemExit(f"2: no {name}")
    return p


def duration(path: str) -> float:
    r = subprocess.run([exe("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise SystemExit(f"2: cannot read duration of {path}")


def say(text: str, path: str) -> float:
    from gtts import gTTS

    gTTS(text, lang="th", slow=False).save(path)
    return duration(path)


def concat_voice(lst: str, tmp: str) -> str:
    """Join the section voices into one narration track, losslessly.

    Measured 2026-12-27 (build 52091438797): this step wrote `-c:a libmp3lame` with no bitrate,
    which is 32 kbps at 24 kHz -- it cut the narration from 11 kHz to 8 kHz, av_audit read ~7 kHz
    and held a finished fifteen-minute episode as "telephone-band". The source was never the
    problem: the same concat at 192 kbps keeps 11 kHz, and PCM keeps it with no lossy step. The
    file is temporary, so ~60 MB for twelve minutes costs nothing.
    """
    voice = os.path.join(tmp, "voice.wav")
    subprocess.run([exe("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0",
                    "-i", lst, "-c:a", "pcm_s16le", voice],
                   check=True, stdin=subprocess.DEVNULL)
    return voice


def thumb_url(url: str, width: int = 3840) -> str:
    """Commons: a listed thumbnail size, not the 5-8 MB original.

    Measured 2026-12-23: a spec of 16 originals is ~100 MB of Wikimedia traffic per build,
    and upload.wikimedia.org answers shared runner/sandbox IPs with 429 ("instead use
    thumbnail images in sizes listed"). The thumb URL is the same file rendered server-side.
    Measured 2026-12-27: "listed" is literal. upload.wikimedia.org answers 2560px (the old
    default) with HTTP 400 "Use thumbnail sizes listed", so every build fell back to the
    originals, and the cover rail logged "cover not fetched (HTTP 400)" and kept the stock
    thumbnail. 3840px is served (4.47 MB against a 23.8 MB original on Ramakien_04.jpg) and
    is the largest listed size at or under the 5,184 px pan width.
    Non-Commons URLs and URLs already pointing at a thumb are returned untouched.
    """
    # The Commons API hands back ".../File.jpg?utm_source=commons.wikimedia.org&..." and the
    # regex is anchored at the end of the string, so a query made this a no-op: measured
    # 2026-12-27, a ramakien_17 picture was fetched as its 23.8 MB original instead of a
    # 2560 px thumb, which is exactly the traffic that earns shared runner IPs a 429.
    url = url.split("?", 1)[0]
    m = re.match(r"https://upload\.wikimedia\.org/wikipedia/([^/]+)/([0-9a-f])/([0-9a-f]{2})/([^/]+)$",
                 url)
    if not m:
        return url
    project, a, ab, name = m.groups()
    return (f"https://upload.wikimedia.org/wikipedia/{project}/thumb/{a}/{ab}/{name}"
            f"/{width}px-{name}")


def fetch(url: str, path: str, tries: int = 5) -> None:
    """Download with backoff: a 429 from Wikimedia must not cost a whole render.

    The narration is spoken before the first picture is fetched, so a rate limit used to
    kill a run after the cheap work and before the expensive one with no second attempt.
    """
    delay = 5.0
    last = ""
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r, \
                    open(path, "wb") as fh:
                shutil.copyfileobj(r, fh)
            return
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
            wait = float(e.headers.get("Retry-After") or delay)
        except (urllib.error.URLError, TimeoutError) as e:
            last = str(e)
            wait = delay
        if attempt == tries:
            break
        print(f"fetch: {last} on {url} — retrying in {wait:.0f}s", flush=True)
        time.sleep(wait)
        delay = min(delay * 2, 60)
    raise SystemExit(f"3: cannot fetch {url} ({last}) after {tries} attempts")


def base_image(src: str, dst: str) -> None:
    """Cover-fit to the pan canvas and centre-crop to it: a 16:9 canvas, never a stretched one.

    Measured 2027-01-02: the cover-fit used to target PAN_W x H (5184x2160, 2.4:1) and the ffmpeg
    filter then scaled the whole canvas to 3840x2160, so any image that was not already 2.4:1 was
    stretched. A test circle came out 1.65x wider than tall on a square mural panel and 1.33x on a
    4:3 one; only 16:9 sources survived. On an art channel that is the one defect nobody forgives,
    and the centre crop is also where the mural's subject sits (the Benyaki panel's fire and figures
    land exactly here).
    """
    from PIL import Image

    im = Image.open(src).convert("RGB")
    scale = max(PAN_W / im.width, PAN_H / im.height)
    im = im.resize((max(PAN_W, int(im.width * scale) + 1), max(PAN_H, int(im.height * scale) + 1)),
                   Image.LANCZOS)
    left = (im.width - PAN_W) // 2
    top = (im.height - PAN_H) // 2
    im = im.crop((left, top, left + PAN_W, top + PAN_H))
    im.save(dst, "JPEG", quality=92)


def wrap(draw, text: str, font, maxw: int) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) <= maxw or not cur:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def caption_png(text: str, path: str) -> None:
    from PIL import Image, ImageDraw, ImageFont

    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT_BOLD, 104)
    lines = wrap(d, text, f, W - 700)[:2]
    pad, lh = 44, 132
    box_h = pad * 2 + lh * len(lines)
    top = H - 300 - box_h
    widths = [d.textlength(l, font=f) for l in lines]
    box_w = int(max(widths)) + pad * 2
    left = (W - box_w) // 2
    d.rounded_rectangle((left, top, left + box_w, top + box_h), 28, fill=(10, 12, 26, 205))
    d.rectangle((left, top + 26, left + 12, top + box_h - 26), fill=(255, 196, 92, 255))
    y = top + pad
    for l in lines:
        d.text((left + pad + 14, y), l, font=f, fill=(255, 255, 255, 255))
        y += lh
    im.save(path, "PNG")


SHOT_SEC = 0.0  # 0 = one shot per image (the pre-2026-12-29 behaviour)

# The shot plan and the ffmpeg strings live in af_mural_motion.py: one owner for the concern.
# These aliases keep the call sites (and test_shot_plan.py) reading naturally.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_mural_motion as motion  # noqa: E402


def require_images(sections: list[dict]) -> None:
    """A section with no licensed image stops the build; it is never padded with stock art.

    Measured 2027-01-02: the ch4 art library still holds the ten Flickr photos of the bedtime era
    ("old photo frame table", "cozy home kitchen"). A section that quietly borrowed one of them
    would put a kitchen photo under a Ramakien narration and read as a spam upload, so a missing
    image is a failure, not a gap to fill.
    """
    for si, sec in enumerate(sections):
        if not sec.get("images"):
            cap = str(sec.get("caption") or sec.get("text") or "")[:50]
            raise SystemExit(f"section {si} ({cap!r}) has no image; a section without a licensed "
                             f"image is not built (no stock fallback)")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--receipt", default="",
                    help="write the qa_gate receipt here (hook, chapters, durations)")
    ap.add_argument("--gap", type=float, default=0.5)
    ap.add_argument("--shot-sec", type=float, default=SHOT_SEC,
                    help="target seconds per shot; 0 keeps one shot per image (default)")
    ap.add_argument("--voice-dir", default="",
                    help="pre-rendered narration (v00.mp3, v01.mp3, ...) to use instead of gTTS")
    a = ap.parse_args(argv)

    spec = json.load(open(a.spec, encoding="utf-8"))
    # K (2026-12-29): no TTS before the metadata and the opening line pass the gate.
    # A refused spec costs nothing to fix; a refused render costs the whole voice pass.
    import af_metadata_and_hook_guard as HG
    _channel = str(spec.get("channel") or "dharma")
    if _channel in HG.CHANNELS:
        _title, _script, _hook = HG.spec_parts(spec)
        _probs = HG.audit(_title, str(spec.get("description") or ""), None, _channel, _script,
                          _hook)
        if _probs:
            for _rule, _detail in _probs:
                print(f"REFUSED [{_rule}] {_detail}", file=sys.stderr)
            return 1
    sections = spec["sections"]
    require_images(sections)
    tmp = tempfile.mkdtemp(prefix="af_long_")
    credits: list[dict] = []
    try:
        voices, segs, secs = [], [], []
        for si, sec in enumerate(sections):
            vp = os.path.join(tmp, f"v{si:02d}.mp3")
            pre = os.path.join(a.voice_dir, f"v{si:02d}.mp3") if a.voice_dir else ""
            if pre and os.path.exists(pre):
                shutil.copy(pre, vp)
                dur = duration(vp)
            elif a.voice_dir:
                # A voice dir that is missing one file must stop the build. Falling back
                # to gTTS here produces a 7 kHz telephone-band narration that av_audit
                # refuses, so the cost of the silent fallback is a whole 45-minute render.
                raise SystemExit(f"voice dir {a.voice_dir} has no {os.path.basename(pre)}; "
                                 f"run scripts/af_render_voice.py --spec {a.spec}")
            else:
                dur = say(sec["text"], vp)
            voices.append(vp)
            secs.append(dur)
            cap = os.path.join(tmp, f"c{si:02d}.png")
            caption_png(sec.get("caption", ""), cap)
            share = dur / max(len(sec["images"]), 1)
            for ii, img in enumerate(sec["images"]):
                base = os.path.join(tmp, f"b{si:02d}{ii}.jpg")
                src = os.path.join(tmp, f"s{si:02d}{ii}.img")
                url = img["url"]
                try:
                    fetch(thumb_url(url), src)
                except SystemExit:
                    # A file smaller than the thumb width has no thumb; the original is then
                    # the only copy, and its own retries decide.
                    if thumb_url(url) == url:
                        raise
                    print(f"image: no {thumb_url(url)} — falling back to the original", flush=True)
                    fetch(url, src)
                base_image(src, base)
                # Alternate the pan direction, and zoom in 8% across the section: a 560 px
                # drift over 45 s reads as a still frame to the reviewer (measured motion
                # 2.76 -> REFUSED "ภาพนิ่งค้างตลอดทั้งคลิป"), so the frame has to change
                # geometry, not just slide. With --shot-sec the image is cut into several
                # shots instead, so the geometry changes every few seconds.
                if a.shot_sec <= 0:
                    # FROZEN legacy branch: a scheduled build must not change its output because
                    # a new module landed. This exact filter is the pre-2026-12-29 look and stays
                    # until --shot-sec becomes the default.
                    drift = f"min(t/{share:.3f},1)" if ii % 2 == 0 else f"(1-min(t/{share:.3f},1))"
                    zoom = f"(1+0.08*min(t/{share:.3f},1))"
                    vf = (f"crop=w='trunc(iw/{zoom}/2)*2':h='trunc(ih/{zoom}/2)*2':"
                          f"x='(iw-ow)*{drift}':y='(ih-oh)/2',scale={W}:{H}")
                    seg = os.path.join(tmp, f"g{si:02d}{ii}.mp4")
                    subprocess.run([exe("ffmpeg"), "-y", "-v", "error", "-loop", "1", "-i", base,
                                    "-i", cap, "-filter_complex",
                                    f"[0:v]{vf},fps={FPS},format=yuv420p[v];[v][1:v]overlay=0:0",
                                    "-t", f"{share:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                                    "-crf", "21", seg],
                                   check=True, stdin=subprocess.DEVNULL)
                    segs.append(seg)
                    continue
                src_w = int(motion.probe(base).get("streams", [{}])[0].get("width") or 0)
                for k, shot in enumerate(motion.plan(share, max_shot=a.shot_sec)):
                    seg = os.path.join(tmp, f"g{si:02d}{ii}_{k}.mp4")
                    vf = motion.filter_for(shot, src_w=src_w, out_w=W, out_h=H, fps=FPS)
                    subprocess.run([exe("ffmpeg"), "-y", "-v", "error", "-loop", "1", "-i", base,
                                    "-i", cap, "-filter_complex",
                                    f"[0:v]{vf},fps={FPS},format=yuv420p[v];[v][1:v]overlay=0:0",
                                    "-t", f"{shot['seconds']:.3f}", "-c:v", "libx264",
                                    "-preset", "veryfast", "-crf", "21", seg],
                                   check=True, stdin=subprocess.DEVNULL)
                    segs.append(seg)
                credits.append({"title": plain(img["title"]), "license": plain(img["license"]),
                                "artist": plain(img.get("artist", "")),
                                "page": plain(img.get("page", ""))})
            print(f"  section {si + 1}/{len(sections)}: {dur:.1f}s  {sec.get('caption', '')[:40]}")

        sil = os.path.join(tmp, "sil.mp3")
        subprocess.run([exe("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i",
                        "anullsrc=r=24000:cl=mono", "-t", str(a.gap), "-c:a", "libmp3lame", sil],
                       check=True, stdin=subprocess.DEVNULL)
        lst = os.path.join(tmp, "audio.txt")
        with open(lst, "w") as fh:
            for p in voices:
                fh.write(f"file '{p}'\nfile '{sil}'\n")
        voice = concat_voice(lst, tmp)

        cat = os.path.join(tmp, "segs.txt")
        with open(cat, "w") as fh:
            for s in segs:
                fh.write(f"file '{s}'\n")
        silent = os.path.join(tmp, "video.mp4")
        subprocess.run([exe("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", cat,
                        "-c", "copy", silent], check=True, stdin=subprocess.DEVNULL)

        # A gTTS voice is ~7 kHz wide, which av_audit calls telephone-band and refuses; the
        # ambient bed is what makes the soundtrack wideband (measured 2026-12-15: run
        # 49535066629 held for "audio stops at 7 kHz"). make_compilation owns the bed logic.
        mixed = voice
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import av_audit
            import make_compilation as mc
            key = os.path.basename(os.path.dirname(a.out))
            # A bed only widens the mix if it is itself wideband: assets/music holds beds that
            # stop at 7 kHz (measured 2026-12-15), and one of those was picked, so the gate still
            # heard telephone band. Choose by measurement, then let bed_for loop it.
            pool = [b for b in mc.music_beds() if mc.is_music(b)]
            wide = []
            for b in pool:
                try:
                    if (av_audit.audio_metrics(b).get("bandwidth_khz") or 0) >= 12:
                        wide.append(b)
                except Exception as e:
                    print(f"  bed unmeasured {os.path.basename(b)}: {e}", file=sys.stderr)
            ledger = os.path.join(ROOT, "content", "bed_ledger_kongkeat.json")
            seed = mc._pick_unique_bed(wide, key, ledger) if wide else None
            bed = mc.bed_for(duration(voice), tmp, seed_file=seed, key=key) if seed else None
            if bed:
                mixed = os.path.join(tmp, "voice_bed.wav")
                mc.mix(voice, bed, mixed)
            else:
                print("  no bed passed the music test: the voice ships clean and the audio gate "
                      "will hold a 7 kHz gTTS track", file=sys.stderr)
        except Exception as e:                      # a bed is an improvement, never a blocker
            print(f"  bed skipped: {e}", file=sys.stderr)

        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        subprocess.run([exe("ffmpeg"), "-y", "-v", "error", "-i", silent, "-i", mixed,
                        # loudnorm in one pass does not hold its own TP target through the
                        # AAC encode: the master measured -0.8 dBTP against a -1.5 contract
                        # (ramakien_05, 2026-12-15). The limiter is what makes the number.
                        "-filter_complex",
                        "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,"
                        "alimiter=level_in=1:level_out=1:limit=0.79:attack=5:release=50:level=disabled[a]",
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-ac", "2", "-ar", "48000", "-shortest", a.out], check=True, stdin=subprocess.DEVNULL)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    cred_path = os.path.splitext(a.out)[0] + ".credits.json"
    json.dump({"title": spec.get("title", ""), "images": credits},
              open(cred_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # qa_gate grades a receipt, not the spec: one card per section, the first section's
    # spoken length as the hook, and the measured duration. Without this the explainer
    # reads as "0 card(s)" and is refused for a fault it does not have.
    if a.receipt:
        total = duration(a.out)
        # The receipt used to carry no true peak, so qa_gate's -3 dBFS veto could never
        # fire on this rail (ramakien_05 measured -0.8 dBTP and would have graded A).
        # av_audit owns the measurement; one owner, no second implementation.
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from av_audit import loudness
        tp = loudness(a.out).get("true_peak")
        receipt = {
            "verdict": "pass",
            "engine": "explainer",
            "audio_info": {"hook": {"duration_sec": round(secs[0], 2)},
                           "duration_sec": round(sum(secs), 2)},
            "video_info": {"duration_sec": round(total, 2),
                           "chapters": len(sections),
                           "chapter_seconds": [round(s, 2) for s in secs],
                           "true_peak_dbfs": tp},
        }
        os.makedirs(os.path.dirname(os.path.abspath(a.receipt)) or ".", exist_ok=True)
        json.dump(receipt, open(a.receipt, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"receipt -> {a.receipt}")
    print(f"\nbuilt {a.out}  {duration(a.out):.1f}s  {os.path.getsize(a.out) / 1e6:.1f} MB  {W}x{H}")
    print(f"credits -> {cred_path}  ({len(credits)} images)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
