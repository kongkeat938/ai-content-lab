#!/usr/bin/env python3
"""Fetch real CC0 instrumental music beds from Openverse, and prove each is music.

The pack that stood here first (AERIS) turned out to be six single sine tones,
not music: every Short carried a beep. So this script does not trust a filename
or a licence note -- it measures every download with the same test the validator
uses (scripts/test_music_beds.py) and refuses a bed that is not music.

Openverse's audio index fronts Freesound; filtering to `license=cc0` keeps the
download free of attribution conditions (credit is still written to
provenance.json and shown on the page). The bed is trimmed to a loopable length
and levelled well under the voice, so the mix stage only nudges it.

    python3 scripts/fetch_music.py --out-dir assets/music
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

API = "https://api.openverse.org/v1/audio/"
UA = {"User-Agent": "ai-content-lab/1.0 (free-content pipeline; contact: kongkeat938)"}
# (mood, query). Several queries per mood: the owner forbade repeating a bed, so
# the library must be deep enough that a channel's clips rotate for a long time
# before any bed comes round again. A bed is instrumental by construction -- a
# vocal bed fights the narration for the ear (panel advice, 2026-11-07).
MOODS = [
    ("calm", "calm ambient music"),
    ("calm", "soft piano relaxation"),
    ("warm", "acoustic guitar instrumental"),
    ("warm", "warm koto instrumental"),
    ("sad", "sad piano instrumental"),
    ("sad", "melancholy cello instrumental"),
    ("hopeful", "positive background music"),
    ("hopeful", "uplifting acoustic instrumental"),
    ("mystic", "mystic ambient music"),
    ("mystic", "meditative flute music"),
    ("epic", "epic cinematic music"),
    ("epic", "orchestral strings instrumental"),
    # Measured 2026-12-01: all 54 provenance beds were claimed, so the "no two
    # clips share a bed" rule blocked every new Short. The dharma channel sleeps,
    # so the calm searches are the ones that matter most.
    ("calm", "singing bowl meditation instrumental"),
    ("calm", "rain sounds for sleep instrumental"),
    ("calm", "soft ambient pads sleep music"),
    ("calm", "hang drum meditation instrumental"),
    ("calm", "lofi sleep instrumental"),
    ("mystic", "thai classical instrumental"),
    ("warm", "warm piano nocturne instrumental"),
]


def _validator():
    """Load measure() from the committed validator so the test is never copied."""
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "test_music_beds", os.path.join(here, "test_music_beds.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.measure


def search(query: str, min_sec: int = 60, page_size: int = 8, page: int = 1) -> list:
    """One page of Openverse results. `page` walks deeper than the first screen:
    measured 2026-12-01, every query returned the same eight tracks, so a top-up
    that never paged could not add a bed once the first screen was claimed."""
    q = urllib.parse.urlencode({"q": query, "license": "cc0", "page_size": page_size,
                                "page": page, "duration_min": min_sec,
                                "duration_max": 600})
    req = urllib.request.Request(f"{API}?{q}", headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=25)).get("results", [])


def to_bed(src: str, out: str, seconds: float = 50.0) -> bool:
    """Trim to a loopable bed at a level that sits under a narration.

    -22 LUFS is well below the voice, so the mix stage only nudges it; the fades
    stop the loop point clicking when the bed repeats under a longer clip.
    """
    af = (f"atrim=start=8:duration={seconds},asetpts=PTS-STARTPTS,"
          f"afade=t=in:d=1.5,afade=t=out:st={seconds - 2}:d=2,"
          "loudnorm=I=-22:TP=-4:LRA=11")
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-i", src, "-af", af, "-ar", "48000", "-ac", "2",
                        "-b:a", "96k", out], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"    ffmpeg failed: {r.stderr[-140:]}", file=sys.stderr)
        return False
    return True


def free_dest(dest: str) -> str | None:
    """A name that is not already taken.

    Measured 2026-12-12: two different tracks slugged to the same filename and the
    second download silently replaced a bed that a published video had already
    used -- the ledger then described audio that was no longer in the file.
    """
    if not os.path.exists(dest):
        return dest
    stem, ext = os.path.splitext(dest)
    for i in range(2, 100):
        cand = f"{stem}-{i}{ext}"
        if not os.path.exists(cand):
            return cand
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="assets/music")
    ap.add_argument("--seconds", type=float, default=50.0)
    ap.add_argument("--per-query", type=int, default=3,
                    help="beds to keep per query (the library is topped up, not "
                         "replaced, so a re-run deepens it)")
    args = ap.parse_args()
    measure = _validator()

    os.makedirs(args.out_dir, exist_ok=True)
    tmp = os.path.join(args.out_dir, "_tmp")
    os.makedirs(tmp, exist_ok=True)

    prov_path = os.path.join(args.out_dir, "provenance.json")
    beds, seen = [], set()
    if os.path.exists(prov_path):
        try:
            with open(prov_path, encoding="utf-8") as fh:
                for b in json.load(fh).get("beds", []):
                    beds.append(b)
                    if b.get("source"):
                        seen.add(b["source"])
                    seen.add(b["file"])
        except (OSError, ValueError):
            pass

    added, n = 0, 0
    for mood, query in MOODS:
        print(f"== {mood}: {query}")
        kept = 0
        results = []
        for page in (1, 2, 3):
            results.extend(search(query, page_size=max(args.per_query * 2, 8), page=page))
            if len(results) > args.per_query * 6:
                break
        for r in results:
            if kept >= args.per_query:
                break
            url = r.get("url")
            if not url or r.get("foreign_landing_url") in seen:
                continue
            raw = os.path.join(tmp, f"{mood}.mp3")
            try:
                with open(raw, "wb") as fh:
                    fh.write(urllib.request.urlopen(
                        urllib.request.Request(url, headers=UA), timeout=60).read())
            except Exception as e:  # noqa: BLE001
                print(f"   download failed: {str(e)[:70]}", file=sys.stderr)
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", str(r.get("title", mood)).lower()).strip("-")[:28]
            dest = free_dest(os.path.join(args.out_dir, f"bed-{mood}-{slug or kept}.mp3"))
            if not dest or not to_bed(raw, dest, args.seconds):
                continue
            try:
                m = measure(dest)
            except Exception as e:  # noqa: BLE001
                print(f"   measure failed: {str(e)[:70]}", file=sys.stderr)
                if os.path.exists(dest):
                    os.remove(dest)     # never leave an unreadable bed in the library
                continue
            if not m["is_music"]:
                print(f"   skip (not music): share={m['tone_share']} parts={m['partials']}")
                if os.path.exists(dest):
                    os.remove(dest)
                continue
            beds.append({"file": os.path.basename(dest), "id": f"bed-{mood}-{kept}",
                         "mood": mood, "title": r.get("title"), "creator": r.get("creator"),
                         "source": r.get("foreign_landing_url"), "license": "CC0-1.0"})
            seen.add(r.get("foreign_landing_url"))
            print(f"   OK share={m['tone_share']} parts={m['partials']} | {str(r.get('title'))[:40]}")
            kept += 1
            n += 1
        added += kept
        raw = os.path.join(tmp, f"{mood}.mp3")
        if os.path.exists(raw):
            os.remove(raw)
    try:
        os.rmdir(tmp)
    except OSError:
        pass

    with open(prov_path, "w", encoding="utf-8") as fh:
        json.dump({"pack": "Openverse / Freesound CC0", "license": "CC0-1.0",
                   "note": "Every bed measured as music before use -- see "
                           "scripts/test_music_beds.py.",
                   "credit": "See each bed's creator (CC0-1.0, Openverse/Freesound)",
                   "beds": beds}, fh, ensure_ascii=False, indent=2)
    print(f"added {added} beds this run; {len(beds)} in the library -> {args.out_dir}")
    return 0 if added > 0 or beds else 1


if __name__ == "__main__":
    sys.exit(main())
