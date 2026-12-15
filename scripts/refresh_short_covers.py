#!/usr/bin/env python3
"""Re-cut the live Shorts whose cover repeats another Short's cover.

Measured 2026-12-15 (K: "ไปแก้ภาพปกเก่าที่อัพไปแล้วที่ภาพซ้ำกันให้หมด ทั้งคลิปยาวและสั้น"):
`refresh_covers.py` cleared the long-forms (17 genx + 25 dharma, 0 repeats left), but the
227 dharma and 167 genx Shorts were never measured. This reads each live cover from the
CDN, compares the 8x8 luminance signature (the same measure `refresh_covers.py` uses),
and re-cuts every member of a repeat group except the oldest, from its own title and its
own procedural art seed, so no two live Shorts wear the same picture.

    python3 scripts/refresh_short_covers.py                        # report only
    python3 scripts/refresh_short_covers.py --channel dharma --limit 40 --apply
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import generative_art  # noqa: E402
import make_short_thumbnail as MST  # noqa: E402
import refresh_covers as RC  # noqa: E402
import set_thumbnails as ST  # noqa: E402

SHORTS = {"genx": "content/ch1_shorts.json", "dharma": "content/ch2_shorts.json"}


def live_image(video_id: str):
    """maxres, then hq: a Short uploaded minutes ago has no maxres yet (404)."""
    for name in ("maxresdefault", "hqdefault", "mqdefault"):
        try:
            return RC._img(RC.fetch(f"https://i.ytimg.com/vi/{video_id}/{name}.jpg"
                                    f"?cb={int(__import__('time').time())}"))
        except Exception:  # noqa: BLE001 -- a missing size is not an error
            continue
    return None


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


def clusters(rows: list[dict], covers: dict, tol: float) -> list[list[dict]]:
    """Connected groups of covers that read as the same picture, oldest first."""
    from PIL import ImageChops, ImageStat
    ids = [r["id"] for r in rows]
    parent = {i: i for i in ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            d = ImageStat.Stat(ImageChops.difference(RC._sig(covers[a]),
                                                     RC._sig(covers[b]))).mean[0]
            if d < tol:
                parent[find(a)] = find(b)
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(find(r["id"]), []).append(r)
    return [g for g in out.values() if len(g) > 1]


def groups(slug: str, verbose: bool = True, tol: float = 1.5) -> tuple[list[dict], dict]:
    rows = shorts(slug)
    covers = {}
    missing = []
    for r in rows:
        im = live_image(r["id"])
        if im is None:
            missing.append(r["id"])
            continue
        covers[r["id"]] = im
    live_rows = [r for r in rows if r["id"] in covers]
    out = []
    for group in clusters(live_rows, covers, tol):
        oldest = group[0]
        for r in group[1:]:
            out.append({"id": r["id"], "title": r["title"], "repeats": oldest["id"],
                        "distance": round(RC.nearest(covers[r["id"]], covers,
                                                     r["id"])[1], 2), "keep": False})
        out.append({"id": oldest["id"], "title": oldest["title"],
                    "repeats": group[1]["id"],
                    "distance": round(RC.nearest(covers[oldest["id"]], covers,
                                                 oldest["id"])[1], 2), "keep": True})
    if verbose:
        n_cut = sum(1 for g in out if not g["keep"])
        print(f"== {slug}: {len(live_rows)} live Shorts readable, {len(missing)} unreadable, "
              f"{len(out) - n_cut} groups at d8<{tol}, {n_cut} covers to re-cut")
        for g in out:
            print(f"  {g['id']} d8={g['distance']:4.1f} group-of {g['repeats']} "
                  f"{'KEEP' if g['keep'] else 're-cut'}  {g['title'][:44]}")
    return out, covers


GENS = ("contour", "moire", "reaction", "attractor", "voronoi", "truchet")
PALS = ("midnight", "ink", "teal", "violet", "ember", "rose", "sage", "sand")


def new_cover(entry: dict, taken: dict, tmp: str) -> tuple[str, float]:
    """Render art from a seed of this Short's own id, keeping only a render with structure.

    Measured 2026-12-15: `truchet` and `dgrowth` on some seeds paint a flat field with a
    few border lines (mean 159, std 29, no detail) -- that cover reads as empty. The
    first generator whose own `metrics()` show detail and contrast is used instead, so a
    cover is never a blank colour.
    """
    seed = int(hashlib.md5(entry["id"].encode()).hexdigest()[:8], 16)
    art_path = os.path.join(tmp, f"art_{entry['id']}.png")
    best = None
    for i, name in enumerate(GENS):
        im = generative_art.generate(name, seed + i, 1080, PALS[(seed + i) % len(PALS)])
        m = generative_art.metrics(im)
        score = m["detail"] * min(1.0, m["std"] / 45.0)
        if best is None or score > best[0]:
            best = (score, im)
        if m["detail"] >= 18 and m["std"] >= 45:
            best = (score, im)
            break
    best[1].save(art_path)
    out = os.path.join(ROOT, "assets", "branding", "shorts", f"{entry['id']}.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    MST.build(art_path, None, entry["title"], out)
    near = RC.nearest(RC._img(open(out, "rb").read()), taken, entry["id"])
    return out, (near[1] if near else 99.0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--channel", default="", help="genx | dharma (default: both)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--only", action="append", help="video id (repeatable): re-cut it now")
    ap.add_argument("--tol", type=float, default=1.5,
                    help="8x8 mean-abs-diff under which two covers are the same picture")
    a = ap.parse_args()
    slugs = [a.channel] if a.channel else list(SHORTS)
    total = {"groups": 0, "recut": 0, "set": 0, "failed": 0}
    for slug in slugs:
        out, covers = groups(slug, verbose=not a.json, tol=a.tol)
        todo = [g for g in out if not g["keep"]]
        if a.only:
            todo = [{"id": i, "title": next((r["title"] for r in shorts(slug)
                                             if r["id"] == i), ""), "repeats": "",
                     "distance": 0.0, "keep": False} for i in a.only]
        total["groups"] += len(out)
        total["recut"] += len(todo)
        if not a.apply or not todo:
            continue
        token = ST.access_token(slug)
        if a.limit:
            todo = todo[:a.limit]
        with tempfile.TemporaryDirectory() as tmp:
            for entry in todo:
                path, dist = new_cover(entry, covers, tmp)
                if dist < RC.SAME_COVER:
                    print(f"  {entry['id']}: new cover still d8={dist:.2f} -- not set")
                    total["failed"] += 1
                    continue
                good, msg = ST.set_thumbnail(entry["id"], path, token)
                if good:
                    total["set"] += 1
                    covers[entry["id"]] = RC._img(open(path, "rb").read())
                    print(f"  {entry['id']}: set (nearest other cover d8={dist:.1f})")
                elif "quotaExceeded" in msg:
                    print(f"  {entry['id']}: deferred (quota resets 08:00 UTC)")
                    break
                else:
                    print(f"  {entry['id']}: FAIL {msg}")
                    total["failed"] += 1
    if a.json:
        print(json.dumps(total, ensure_ascii=False))
    else:
        print(f"\nrepeat groups {total['groups']}, to re-cut {total['recut']}, "
              f"set {total['set']}, failed {total['failed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
