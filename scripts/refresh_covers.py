#!/usr/bin/env python3
"""Re-cut a live long-form's cover when it repeats another video's, or is too dark to read.

Measured 2026-12-15 (K: "ภาพปกก็สามารถเลือกและแก้ไขได้ใน youtube studio ... ทำไมใช้แต่
ปกซ้ำๆกัน"): of 41 live long-forms, three pairs carried a *visually identical* cover
(8x8 mean-abs-diff 0.0-0.1 -- `night_dharma_01.jpg` was literally shared by two videos),
four sat below the luma floor (one at 16), and five dharma titles differed only in
`ฉบับที่ N`.

Cause: the poster template prints the channel's brand line in one fixed place over one
dark photo, so two builds that share a photo look the same at thumbnail size.

This tool measures every live cover, re-cuts the ones that repeat or are too dark, gives a
generic rail title the set's own hook, keeps the previous cover in `assets/branding/prev/`
so the change is reversible, and prints the distance it achieved.

    python3 scripts/refresh_covers.py                          # report only
    python3 scripts/refresh_covers.py --channel dharma --retitle --apply
"""
import argparse
import datetime
import hashlib
import io
import itertools
import json
import os
import re
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import add_release_to_manifest as ARM  # noqa: E402
import yt_auth  # noqa: E402
from cover_measure import (  # noqa: E402  -- one measure for long-form and Shorts
    DARK, DISTINCT, SAME_BG, bg_sig, bg_sim, cover_of)

CHANNELS = {
    "genx": {"manifest": "content/ch1_publish.json",
             "channel_id": "UCI6EfsgM1HNjrYarvigxyrQ",
             "env": "YT_CH1_REFRESH_TOKEN",
             "cover_dir": "assets/branding/genx/thumbs"},
    "dharma": {"manifest": "content/ch2_publish.json",
               "channel_id": "UCM3QO5L_pmj34n1JVlbhh-w",
               "env": "YT_CH2_REFRESH_TOKEN",
               "cover_dir": "assets/branding/dharma/thumbs"},
}

SAME_COVER = SAME_BG   # background cosine at or above this reads as "the same picture"
NOT_DISTINCT = DISTINCT  # a rebuilt cover must stay under this against every other cover


def _img(data: bytes):
    from PIL import Image
    return Image.open(io.BytesIO(data)).convert("RGB")


def _sig(im):
    return im.convert("L").resize((8, 8))


def fetch(url: str, timeout: float = 25.0):
    return urllib.request.urlopen(url, timeout=timeout).read()


def live_cover(video_id: str):
    """YouTube's CDN serves the previous image on the plain URL for hours, so ask for a
    fresh copy -- measuring the cached one re-flags a cover we already replaced."""
    return _img(fetch(f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"
                      f"?cb={int(datetime.datetime.now().timestamp())}"))


def live_matches(video_id: str, path: str, tries: int = 3, wait: float = 6.0) -> bool:
    """A 200 from thumbnails.set is not proof; the live image has to change.

    Measured 2026-12-15 on Shorts: the call answered 200 while the CDN still served the
    previous cover, so an "uploaded" counter alone would have reported a fix that was not
    there.
    """
    mine = bg_sig(_img(open(path, "rb").read()))
    for i in range(tries):
        try:
            live = live_cover(video_id)
        except Exception:  # noqa: BLE001 -- a CDN hiccup is a retry, not a verdict
            live = None
        if live is not None and bg_sim(mine, bg_sig(live)) >= DISTINCT:
            return True
        if i + 1 < tries:
            time.sleep(wait)
    return False


def luma(im) -> float:
    from PIL import ImageStat
    return ImageStat.Stat(im.convert("L")).mean[0]


def repeated(rows, covers, tol: float = SAME_COVER) -> dict:
    """video_id -> (the id whose cover it repeats, background cosine)."""
    sigs = {vid: bg_sig(im) for vid, im in covers.items()}
    out = {}
    for (v1, _t1), (v2, _t2) in itertools.combinations(rows, 2):
        if v1 not in sigs or v2 not in sigs:
            continue
        sim = bg_sim(sigs[v1], sigs[v2])
        if sim >= tol:
            out.setdefault(v1, (v2, sim))
            out.setdefault(v2, (v1, sim))
    return out


def nearest(im, covers: dict, skip: str):
    """(video_id, background cosine) of the closest other cover -- what a viewer confuses."""
    mine = bg_sig(im)
    best = None
    for vid, other in covers.items():
        if vid == skip:
            continue
        sim = bg_sim(mine, bg_sig(other))
        if best is None or sim > best[1]:
            best = (vid, sim)
    return best


def clean_background(im, seed: str = ""):
    """The video's own frame, blurred past legibility and graded, so no two look alike.

    The covers already on YouTube carry the old title burned in; re-using the frame
    as-is stacks new text on old text (measured: 'ธรรมะก่อนนอน 90 นาที' printed over
    'หลับลึกถึงเช้า'). At radius 26 the old title becomes a light band, which keeps the
    photo's mood. Two videos cut from one photo still measured d8 1.5, so the grade and
    the one-sided scrim are what separate them.
    """
    from PIL import Image, ImageEnhance, ImageFilter
    out = im.filter(ImageFilter.GaussianBlur(26))
    digest = hashlib.md5((seed or "x").encode()).digest()
    gain = (1.10, 1.00, 0.90) if digest[0] % 2 == 0 else (0.90, 1.00, 1.10)
    r, g, b = out.split()
    out = Image.merge("RGB", (r.point(lambda v: min(255, v * gain[0])),
                              g.point(lambda v: min(255, v * gain[1])),
                              b.point(lambda v: min(255, v * gain[2]))))
    out = ImageEnhance.Brightness(out).enhance(0.58)
    out = ImageEnhance.Contrast(out).enhance(1.15)
    return _scrim(out, digest[1] % 4)


def _scrim(im, side: int):
    """A one-sided gradient. A colour shift alone leaves the luminance signature equal
    (measured d8 0.0 on a smooth frame), so the separating lever has to be structural."""
    from PIL import Image
    w, h = im.size
    mask = Image.new("L", (w, h))
    px = mask.load()
    for y in range(h):
        for x in range(0, w, 8):
            t = (y / h) if side < 2 else (x / w)
            if side % 2:
                t = 1.0 - t
            v = int(255 * (0.45 + 0.55 * t))
            for dx in range(8):
                if x + dx < w:
                    px[x + dx, y] = v
    return Image.composite(im, Image.new("RGB", (w, h), (0, 0, 0)), mask)


def background_for(video: dict, own_cover, repeated: bool = False, frac: float = 0.2):
    """The video's own art if its release still has it, else its own current cover.

    A cover that repeats another cannot be fixed from the same art -- measured 2026-12-15:
    three genx long-forms share one `source.jpg`, so rebuilding from it reproduces the same
    picture. When that happens the background comes from a frame of the video itself, which
    no other video can have.
    """
    if repeated:
        frame = _frame_from_video(video, frac)
        if frame is not None:
            return frame, "a frame of its own video (its release art repeats another)"
    url = (video.get("video_url") or "").replace("video.mp4", "source.jpg")
    if url.endswith("source.jpg"):
        try:
            return _img(fetch(url, 40)), "release source.jpg"
        except Exception:  # noqa: BLE001
            pass
    return own_cover, "its own live cover"


def _manifest_titles(slug: str, video: dict) -> list:
    """Every other title on the channel, so a new one cannot collide with a live video."""
    man = json.load(open(os.path.join(ROOT, CHANNELS[slug]["manifest"])))
    return [v for v in man["videos"] if v is not video and v.get("title")]


def _recently_covered(video: dict, hours: int = 24) -> bool:
    stamp = video.get("cover_uploaded_at")
    if not stamp:
        return False
    try:
        when = datetime.datetime.fromisoformat(stamp)
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    age = datetime.datetime.now(datetime.timezone.utc) - when
    return age < datetime.timedelta(hours=hours)


def _content_dir(video: dict) -> str:
    """The set this video was built from: the manifest path, else content/<key>.

    A rebuild appends _r2 to the key, so fall back to the base name before giving up.
    """
    for cand in (video.get("content"), os.path.join("content", video.get("key", "")),
                 os.path.join("content", re.sub(r"_r\d+$", "", video.get("key", "")))):
        if cand and os.path.isdir(os.path.join(ROOT, cand)):
            return os.path.join(ROOT, cand)
    return ""


def _build_cover(key: str, text: str, background, covers: dict, vid: str, cover_dir: str,
                 bg_for_attempt=None):
    """Build until the new cover is unlike every other cover in memory.

    `bg_for_attempt(i)` re-draws the background each try: one frame of a video can land
    close to another channel's cover (measured sim 0.904 on the first frame), and a
    different moment of the same video is a different picture.
    """
    clash, rel, new_im = None, "", None
    for attempt in range(4):
        if bg_for_attempt is not None:
            drawn = bg_for_attempt(attempt)
            if drawn and drawn[0] is not None:
                background = drawn[0]
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "bg.png")
            clean_background(background, f"{vid}-{attempt}").save(src)
            rel = ARM.make_cover(key, text, src, cover_dir)
        if not rel:
            return "", None, clash
        new_im = _img(open(os.path.join(ROOT, rel), "rb").read())
        clash = nearest(new_im, covers, vid)
        if clash is None or clash[1] < NOT_DISTINCT:
            return rel, new_im, clash
    # Measured 2026-12-15: rebuilding from the same art reproduced the duplicate and this
    # returned it anyway, which would have uploaded a second copy of the same picture.
    print(f"  {vid}: could not build a cover unlike {clash[0]} (sim {clash[1]:.3f})")
    return "", None, clash


def _release_art(video: dict, local: str):
    """A clean background for a queued build: its release art, else its own cover, else a
    frame of the build itself (a build with no thumbnail would publish the channel default)."""
    url = (video.get("video_url") or "").replace("video.mp4", "source.jpg")
    if url.endswith("source.jpg"):
        try:
            return _img(fetch(url, 40)), "release source.jpg"
        except Exception:  # noqa: BLE001
            pass
    if local and os.path.exists(local):
        return _img(open(local, "rb").read()), "its own queued cover"
    frame = _frame_from_video(video)
    if frame is not None:
        return frame, "a frame of the build"
    return None, ""


def _frame_from_video(video: dict, frac: float = 0.2):
    """ffmpeg reads only the bytes it needs over HTTP range; one frame, 20% in."""
    import subprocess
    import shutil
    url = video.get("video_url") or ""
    if not url or not shutil.which("ffmpeg"):
        return None
    at = max(30, int((video.get("duration_sec") or 300) * frac))
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "frame.jpg")
        try:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(at),
                            "-i", url, "-frames:v", "1", "-q:v", "3", out],
                           check=True, timeout=240,
                           stdin=subprocess.DEVNULL)
        except Exception:  # noqa: BLE001
            return None
        if not os.path.exists(out):
            return None
        return _img(open(out, "rb").read())


def pending_pass(slug: str, cfg: dict, man: dict, covers: dict, apply: bool) -> int:
    """A build waiting in the queue goes out with its own title and a readable cover.

    Measured 2026-12-15: four queued long-forms carried the rail's default title and a
    cover at luma 31-37, and one had no thumbnail at all -- they would have repeated the
    exact defect K reported, one publish later.
    """
    todo = [v for v in man["videos"]
            if not v.get("video_id") and v.get("state") in ("blocked", "queued", "pending")]
    if not todo:
        return 0
    print(f"\n== {slug}: {len(todo)} queued build(s) to fix before they publish")
    fixed = 0
    for v in todo:
        key = v["key"]
        content = _content_dir(v)
        text = v["title"]
        if ARM.is_generic_title(slug, text) and content:
            stated = re.search(r"(\d+)\s*นาที", text)
            minutes = int(stated.group(1)) if stated else max(
                1, round((v.get("duration_sec") or 0) / 60))
            new_title = ARM.unique_title(ARM.distinct_title(slug, minutes, content),
                                         man["videos"])
            if new_title and new_title != text:
                print(f"  {key}: retitle -> {new_title}")
                if apply:
                    v["title"] = new_title
                text = new_title
        local = os.path.join(ROOT, v.get("thumbnail", "")) if v.get("thumbnail") else ""
        bg, src = _release_art(v, local)
        if bg is None:
            print(f"  {key}: no art available, title fixed only")
            continue
        rel, new_im, clash = _build_cover(key, text, bg, covers, key, cfg["cover_dir"])
        if not rel or new_im is None:
            print(f"  {key}: cover build failed, left alone")
            continue
        print(f"  {key}: cover from {src}, luma {luma(new_im):.0f}, "
              f"closest other {('%.1f' % clash[1]) if clash else 'n/a'}")
        covers[key] = new_im
        if apply:
            v["thumbnail"] = rel
        fixed += 1
    if apply and fixed:
        json.dump(man, open(os.path.join(ROOT, cfg["manifest"]), "w"),
                  ensure_ascii=False, indent=1)
    return fixed


def _retitle(yt, slug: str, video: dict, content: str, apply: bool) -> str:
    """Give a rail-default title the set's own hook, keeping the stated length."""
    stated = re.search(r"(\d+)\s*นาที", video["title"])
    minutes = int(stated.group(1)) if stated else max(
        1, round((video.get("duration_sec") or 0) / 60))
    new_title = ARM.unique_title(ARM.distinct_title(slug, minutes, content),
                                 _manifest_titles(slug, video))
    if not new_title or new_title == video["title"]:
        return ""
    print(f"    retitle -> {new_title}")
    if apply:
        sn = yt.videos().list(part="snippet", id=video["video_id"]).execute()["items"][0]["snippet"]
        yt.videos().update(part="snippet", body={"id": video["video_id"], "snippet": {
            "title": new_title,
            "description": sn.get("description", ""),
            "categoryId": sn.get("categoryId", "27"),
            "tags": sn.get("tags", []),
            "defaultLanguage": sn.get("defaultLanguage", "th"),
            "defaultAudioLanguage": sn.get("defaultAudioLanguage", "th"),
        }}).execute()
    video["title"] = new_title
    return new_title


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="upload the new covers")
    ap.add_argument("--limit", type=int, default=0, help="stop after N uploads")
    ap.add_argument("--channel", default="", help="genx | dharma (default: both)")
    ap.add_argument("--retitle", action="store_true",
                    help="also give a generic rail title the set's own hook")
    ap.add_argument("--pending", action="store_true",
                    help="fix builds that are queued but not live yet (no API call)")
    args = ap.parse_args()

    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    prev_dir = os.path.join(ROOT, "assets/branding/prev")
    os.makedirs(prev_dir, exist_ok=True)
    uploaded = 0
    unverified = 0

    for slug, cfg in CHANNELS.items():
        if args.channel and args.channel != slug:
            continue
        man = json.load(open(os.path.join(ROOT, cfg["manifest"])))
        live = [v for v in man["videos"]
                if v.get("video_id") and v.get("state") == "published"]
        if not live:
            continue

        covers, rows = {}, []
        for v in live:
            try:
                covers[v["video_id"]] = live_cover(v["video_id"])
                rows.append((v["video_id"], v["title"]))
            except Exception as exc:  # noqa: BLE001
                print(f"  {v['video_id']}: no cover readable ({exc})")
        # Measured 2026-12-16: three genx long-forms carry a manifest `thumbnail` that is
        # not the picture on the channel (sim 0.11, -0.02, 0.18). The record is a claim;
        # the live image is the truth, so say so every run instead of trusting the field.
        drift = []
        for v in live:
            p = os.path.join(ROOT, v.get("thumbnail") or "")
            if not v.get("thumbnail") or not os.path.exists(p):
                continue
            try:
                if bg_sim(bg_sig(_img(open(p, "rb").read())),
                          bg_sig(covers[v["video_id"]])) < DISTINCT:
                    drift.append(v["video_id"])
            except Exception:  # noqa: BLE001
                pass
        dups = repeated(rows, covers)
        dark = {vid: luma(im) for vid, im in covers.items()
                if luma(im) < ARM.COVER_LUMA_FLOOR}
        # A cover uploaded in the last day is not re-cut: the edge is still serving the
        # old bytes to us and a second pass would blur an already-softened frame.
        # A day-old cover is left alone -- unless it repeats another, which is the defect
        # itself and would otherwise stay hidden for a day.
        fresh = {v["video_id"] for v in live
                 if _recently_covered(v) and v["video_id"] not in dups}
        flagged = [v for v in live if (v["video_id"] in dups or v["video_id"] in dark)
                   and v["video_id"] not in fresh]
        print(f"\n== {slug}: {len(live)} live, {len(dups)} repeat another cover, "
              f"{len(dark)} below luma {ARM.COVER_LUMA_FLOOR:.0f}, {len(flagged)} to re-cut"
              + (f", {len(drift)} whose manifest file is not what is live" if drift else ""))
        for v in flagged:
            vid = v["video_id"]
            why = []
            if vid in dups:
                why.append(f"same as {dups[vid][0]} (sim {dups[vid][1]:.3f})")
            if vid in dark:
                why.append(f"luma {dark[vid]:.0f}")
            print(f"  {vid}  {', '.join(why):38s} {v['title'][:40]}")
        if args.pending:
            pending_pass(slug, cfg, man, covers, args.apply)
        if not flagged:
            continue

        yt = None
        if args.apply:
            os.environ["YT_REFRESH_TOKEN"] = os.environ[cfg["env"]]
            yt_auth.TOKEN_PATH = os.path.expanduser(
                f"~/.config/content-lab/yt_token_{slug}.json")
            yt = build("youtube", "v3",
                       credentials=yt_auth.load_credentials(cfg["channel_id"]),
                       cache_discovery=False)

        for v in flagged:
            if args.limit and uploaded >= args.limit:
                break
            vid, key = v["video_id"], v["key"]
            bg, src = background_for(v, covers[vid], repeated=vid in dups)
            covers[vid].save(os.path.join(prev_dir, f"{slug}_{vid}.jpg"), quality=90)

            content = _content_dir(v)
            generic = ARM.is_generic_title(slug, v["title"])
            text = (ARM.theme_from_content(content) or v["title"]) if generic else v["title"]
            if args.retitle and generic:
                text = _retitle(yt, slug, v, content, args.apply) or text

            bg_for_attempt = None
            if vid in dups:
                bg_for_attempt = (lambda i, v=v: background_for(
                    v, covers[vid], repeated=True, frac=(0.2, 0.45, 0.7, 0.35)[i % 4]))
            rel, new_im, clash = _build_cover(key, text, bg, covers, vid, cfg["cover_dir"],
                                              bg_for_attempt=bg_for_attempt)
            if not rel or new_im is None:
                print(f"  {vid}: cover build failed, left alone")
                continue
            print(f"  {vid}: new cover from {src}, luma {luma(new_im):.0f}, "
                  f"closest other {('%.1f' % clash[1]) if clash else 'n/a'}")
            if not args.apply:
                continue
            try:
                yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(
                    os.path.join(ROOT, rel), mimetype="image/jpeg")).execute()
            except HttpError as exc:
                print(f"    upload refused: {str(exc)[:120]}")
                continue
            if not live_matches(vid, os.path.join(ROOT, rel)):
                print("    set but the live cover did not change", file=sys.stderr)
                unverified += 1
                continue
            v["thumbnail"] = rel
            v["cover_uploaded_at"] = datetime.datetime.now(
                datetime.timezone.utc).isoformat(timespec="seconds")
            json.dump(man, open(os.path.join(ROOT, cfg["manifest"]), "w"),
                      ensure_ascii=False, indent=1)
            covers[vid] = new_im
            uploaded += 1

    if args.apply and uploaded:
        print(f"\nuploaded and verified {uploaded} covers")
    return 1 if unverified else 0


if __name__ == "__main__":
    sys.exit(main())
