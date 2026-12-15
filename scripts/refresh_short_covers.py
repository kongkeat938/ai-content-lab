#!/usr/bin/env python3
"""Re-cut live Shorts whose cover a viewer would read as the same picture as another.

Measured 2026-12-15 (K: "ยังมีภาพปกซ้ำกันอีกเยอะเลย ... ถึงตัวหนังสือบนหน้าปกไม่ซ้ำกันก็ไม่ได้").
The first pass compared 8x8 mean luminance (`refresh_covers._sig`) and found 15 repeats.
It was blind in two ways, both measured on the 224 readable dharma Shorts:

  1. The measure reads the TEXT. Two covers cut from one art piece but titled differently
     differ in every 8x8 cell, so d8 stayed above 1.5 while the picture underneath was
     identical (UXr5BJku0Ro / PdPu9IHiQTo: background cosine 0.999).
  2. Almost every cover is near-black: median luma 28.8 on dharma (199 of 224 under 45),
     32.6 on genx. A black poster with gold text reads as the same cover whatever is
     painted behind the text.

So this tool measures the BACKGROUND, not the text: the cover is shrunk to 270x480, run
through a 9px median filter (glyph strokes are thinner than that and vanish), shrunk to
32x32 and mean/std normalised. Two covers whose backgrounds correlate >= SAME_BG are one
picture. A cover under DARK luma is re-cut regardless. Every kept cover must be under
DISTINCT from every cover kept before it, so a re-cut cannot create a new repeat.

    python3 scripts/refresh_short_covers.py                       # report only
    python3 scripts/refresh_short_covers.py --channel dharma --budget 120 --apply

`thumbnails.set` costs 50 quota units, so --budget caps the uploads per run (default 120
= 6,000 units) and content/short_covers_recut.json makes the next run resume.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import generative_art  # noqa: E402
import make_short_thumbnail as MST  # noqa: E402
import refresh_covers as RC  # noqa: E402
import set_thumbnails as ST  # noqa: E402

SHORTS = {"genx": "content/ch1_shorts.json", "dharma": "content/ch2_shorts.json"}
LEDGER = os.path.join(ROOT, "content", "short_covers_recut.json")
GENS = ("contour", "moire", "reaction", "attractor", "voronoi", "truchet")
PALS = ("midnight", "ink", "teal", "violet", "ember", "rose", "sage", "sand")


def cover_of(im):
    """The cover itself out of YouTube's 16:9 canvas.

    Measured 2026-12-15: maxresdefault for a Short is NOT the cover -- it is the video's
    own frame with the portrait cover pasted down the middle (1280x720, cover 405 wide).
    Reading the whole canvas called a bright new cover "dark (luma 44)" and made two
    different covers look alike. Every Shorts cover we cut is 1080x1920, so on a 16:9
    canvas the cover is the centred 9:16 strip; a strip that is missing just means the
    centre of the frame, which is still the right thing to compare.
    """
    w, h = im.size
    if w / h < 1.6:
        return im
    sw = round(h * 9 / 16)
    left = (w - sw) // 2
    return im.crop((left, 0, left + sw, h)) if left > 0 else im


def live_image(video_id: str):
    """maxres, then hq: a Short uploaded minutes ago has no maxres yet (404)."""
    for name in ("maxresdefault", "hqdefault", "mqdefault"):
        try:
            return cover_of(RC._img(RC.fetch(f"https://i.ytimg.com/vi/{video_id}/{name}.jpg"
                                             f"?cb={int(time.time())}")))
        except Exception:  # noqa: BLE001 -- a missing size is not an error
            continue
    return None


from cover_measure import (  # noqa: E402  -- one measure for long-form and Shorts
    DARK, DISTINCT, SAME_BG, bg_sig, bg_sim, cover_of, luma)


def shorts(slug: str) -> list[dict]:
    with open(os.path.join(ROOT, SHORTS[slug]), encoding="utf-8") as fh:
        man = json.load(fh)
    rows = []
    for key, v in man["shorts"].items():
        if not isinstance(v, dict) or not v.get("video_id"):
            continue
        rows.append({"key": key, "id": v["video_id"], "title": v.get("title", ""),
                     "posted_at": v.get("posted_at", "")})
    rows.sort(key=lambda r: r["posted_at"] or "9999")
    return rows


def plan(rows: list[dict], covers: dict) -> list[dict]:
    """Oldest first: keep a cover only if it is bright enough and unlike every kept one."""
    kept: list[dict] = []
    out = []
    for r in rows:
        im = covers.get(r["id"])
        if im is None:
            out.append({**r, "why": None, "skip": "no cover readable"})
            continue
        sig, lum = bg_sig(im), luma(im)
        worst = max(((bg_sim(sig, k["sig"]), k["id"]) for k in kept), default=(0.0, "-"))
        why = None
        if lum < DARK:
            why = f"dark (luma {lum:.0f})"
        elif worst[0] >= SAME_BG:
            why = f"same picture as {worst[1]} ({worst[0]:.3f})"
        if why:
            out.append({**r, "sig": sig, "luma": lum, "why": why, "worst": worst[0]})
        else:
            kept.append({"id": r["id"], "sig": sig, "luma": lum})
            out.append({**r, "sig": sig, "luma": lum, "why": None, "worst": worst[0]})
    return out


def verify_set(video_id: str, path: str, tries: int = 3, wait: float = 6.0) -> bool:
    """Does the live cover now show the file we just set?

    Measured 2026-12-15: `thumbnails.set` answered 200 while i.ytimg.com still served the
    old image, so a run could spend 4,000 quota units and change nothing. The CDN settled
    within seconds for every cover measured that day, so three reads a few seconds apart
    separate "not yet" from "did not apply".
    """
    mine = bg_sig(Image.open(path).convert("RGB"))
    for i in range(tries):
        live = live_image(video_id)
        if live is not None and bg_sim(mine, bg_sig(live)) >= DISTINCT:
            return True
        if i + 1 < tries:
            time.sleep(wait)
    return False


def new_cover(entry: dict, kept: list[np.ndarray], tmp: str) -> tuple[str, float, float]:
    """Art seeded by this Short's own id, rejected while it resembles a kept cover."""
    seed = int(hashlib.md5(entry["id"].encode()).hexdigest()[:8], 16)
    art_path = os.path.join(tmp, f"art_{entry['id']}.png")
    out = os.path.join(ROOT, "assets", "branding", "shorts", f"{entry['id']}.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cand = os.path.join(tmp, f"cand_{entry['id']}.jpg")
    best = None
    for i, name in enumerate(GENS):
        for j, pal in enumerate(PALS):
            im = generative_art.generate(name, seed + i + j * 7, 1080, pal)
            m = generative_art.metrics(im)
            if m["detail"] < 18 or m["std"] < 45:
                continue  # a flat field reads as an empty cover
            im.save(art_path)
            MST.build(art_path, None, entry["title"], cand)
            made = Image.open(cand).convert("RGB")
            sig, lum = bg_sig(made), luma(made)
            worst = max((bg_sim(sig, k) for k in kept), default=0.0)
            if lum >= DARK + 15 and worst < DISTINCT:
                shutil.copyfile(cand, out)
                return out, worst, lum
            if best is None or worst < best[1]:
                best = (cand, worst, lum)
    if best is None:
        raise SystemExit(f"{entry['id']}: no generator produced a structured cover")
    shutil.copyfile(best[0], out)
    return out, best[1], best[2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", choices=sorted(SHORTS), action="append")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--budget", type=int, default=120,
                    help="max thumbnails.set per run (50 quota units each)")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    ledger = json.load(open(LEDGER, encoding="utf-8")) if os.path.exists(LEDGER) else {}
    total = {"plan": 0, "set": 0, "failed": 0, "unverified": 0, "kept": 0, "blind": 0}
    for slug in args.channel or ["genx", "dharma"]:
        rows = shorts(slug)
        covers = {}
        for r in rows:
            im = live_image(r["id"])
            if im is not None:
                covers[r["id"]] = im
        todo = plan(rows, covers)
        need = [t for t in todo if t.get("why")]
        print(f"== {slug}: {len(covers)} live Shorts readable, {len(rows) - len(covers)} "
              f"unreadable, {len(need)} covers to re-cut (dark <{DARK:.0f} or same picture "
              f">={SAME_BG}), {len(todo) - len(need)} keep")
        total["plan"] += len(need)
        total["kept"] += len(todo) - len(need)
        total["blind"] += len(rows) - len(covers)
        if args.limit:
            need = need[:args.limit]
        kept = [t["sig"] for t in todo if "sig" in t and not t.get("why")]
        with tempfile.TemporaryDirectory() as tmp:
            for t in need:
                if args.apply and total["set"] >= args.budget:
                    print(f"  {t['id']}: deferred (budget {args.budget} reached)")
                    continue
                print(f"  {t['id']}: {t['why']}")
                if not args.apply:
                    continue
                path, worst, lum = new_cover(t, kept, tmp)
                ok, msg = ST.set_thumbnail(t["id"], path, ST.access_token(slug))
                if not ok:
                    if "quotaExceeded" in msg:
                        # Expected on a busy day: 50 units a cover against one shared
                        # 10,000/day project quota. Stop cleanly; the next tick resumes.
                        print("    quota spent; stopping this run", file=sys.stderr)
                        break
                    print(f"    FAILED: {msg[:120]}")
                    total["failed"] += 1
                    continue
                total["set"] += 1
                if not verify_set(t["id"], path):
                    # Accepted by the API but not on the channel: do not call that a fix.
                    total["unverified"] += 1
                    print("    set but the live cover is still another picture", file=sys.stderr)
                    continue
                kept.append(bg_sig(Image.open(path).convert("RGB")))
                ledger[t["id"]] = {"channel": slug, "at": time.strftime("%Y-%m-%dT%H:%MZ"),
                                   "why": t["why"], "luma": round(lum, 1),
                                   "nearest_kept": round(worst, 3)}
                json.dump(ledger, open(LEDGER, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
                print(f"    set and live (luma {lum:.0f}, nearest kept {worst:.3f})")
    print(f"\nto re-cut {total['plan']}, keep {total['kept']}, unreadable {total['blind']}, "
          f"set {total['set']}, unverified {total['unverified']}, failed {total['failed']}")
    return 1 if (total["failed"] or total["unverified"]) else 0


if __name__ == "__main__":
    sys.exit(main())
