#!/usr/bin/env python3
"""Turn a public request into a ready-to-send message — and stop there.

    python3 scripts/proposal_draft.py --top 10
    python3 scripts/proposal_draft.py --rebuild --top 50
    python3 scripts/proposal_draft.py --report

Each draft quotes the buyer's own headline, picks the package that fits their
budget, and names the sample that matches the brief. Everything it says about
us is checkable (price from content/packages.json, samples we made ourselves).

Nothing here sends anything: there is no mail, no POST, no browser. A draft is a
file a human reads and sends, and `status` starts at "draft" and only changes
when a human says so.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROSPECTS = os.environ.get("PROSPECT_STORE") or os.path.join(ROOT, "content", "prospects_external.json")
OUTDIR = os.environ.get("PROPOSAL_DIR") or os.path.join(ROOT, "content", "proposals")
PORTFOLIO = "https://kongkeat938.github.io/ai-content-lab/portfolio/"
USD_THB = 35.0

FIT = ("9:16", "vertical", "short", "reel", "tiktok", "reels", "shorts", "30 second", "60 second",
       "15 second", "20 second", "instagram", "youtube short")
VOLUME = ("per week", "weekly", "monthly", "batch", "series", "multiple", "ongoing", "daily")
THAI = re.compile(r"[\u0e00-\u0e7f]")
# We cut clips out of footage a client already owns. Work that needs animation,
# avatars, 3D or a whole production pipeline is not ours to promise.
NOT_OURS = ("animat", "avatar", "3d ", "motion graphic", "explainer", "whiteboard", "vfx",
            "website", "app development", "logo design", "voice over artist", "ai film",
            "ai video generator", "ai animation", "game", "seo", "backlink")


def load(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def budget_thb(text: str) -> float | None:
    if not text:
        return None
    m = re.search(r"([$฿€£])\s?([\d,]+(?:\.\d+)?)", text)
    if m:
        val = float(m.group(2).replace(",", ""))
        return val if m.group(1) == "฿" else val * USD_THB
    m = re.search(r"([\d,]+(?:\.\d+)?)\s?(thb|usd)", text, re.I)
    if m:
        val = float(m.group(1).replace(",", ""))
        return val if m.group(2).lower() == "thb" else val * USD_THB
    return None


def fits_service(item: dict) -> tuple[bool, str]:
    blob = f"{item.get('title','')} {item.get('text','')}".lower()
    bad = [t for t in NOT_OURS if t in blob]
    if bad:
        return False, f"not our service: {bad[0]}"
    good = [t for t in ("edit", "cut", "clip", "reel", "short", "tiktok", "youtube") if t in blob]
    if not good:
        return False, "no editing vocabulary"
    return True, ""


def score(item: dict) -> tuple[int, list[str]]:
    """0-100. Every component is visible in `why` so a ranking can be argued with."""
    why, s = [], 0
    blob = f"{item.get('title','')} {item.get('text','')}".lower()
    b = budget_thb(item.get("budget_text", ""))
    if b is None:
        why.append("no budget stated (+0)")
    elif b >= 1000:
        s += 30; why.append(f"budget ≈{b:.0f} THB (+30)")
    elif b >= 500:
        s += 22; why.append(f"budget ≈{b:.0f} THB (+22)")
    elif b >= 250:
        s += 14; why.append(f"budget ≈{b:.0f} THB (+14)")
    else:
        s += 6; why.append(f"budget ≈{b:.0f} THB — below pack A (+6)")
    if any(t in blob for t in FIT):
        s += 25; why.append("brief names a short-form format (+25)")
    if any(t in blob for t in VOLUME):
        s += 15; why.append("repeat/batch work mentioned (+15)")
    if "verified" in (item.get("contact_public") or "").lower():
        s += 10; why.append("payment method verified by the platform (+10)")
    days = re.search(r"(\d+)\s+days?\s+left", item.get("deadline_text", ""))
    if days and int(days.group(1)) >= 3:
        s += 10; why.append(f"{days.group(1)} days left (+10)")
    return min(s, 100), why


def pick_package(b: float | None, packages: list[dict]) -> dict:
    """The pack that fits the stated budget.

    A budget below pack A is not a reason to quote 490 and hope: the council
    (council3, 2026-11-25) called refusing small jobs a lost first sale, so the
    scope shrinks instead — at pack A's per-clip rate, never at a discount.
    """
    # Pack C stays off the quote sheet until three jobs have shipped (OFFER §1);
    # quoting it now would promise a capacity we have not proven.
    sellable = [p for p in packages if p.get("sellable", True)] or packages
    primary = next(p for p in sellable if p.get("primary"))
    if b is None:
        return primary
    affordable = [p for p in sorted(sellable, key=lambda p: p["price"]) if p["price"] <= b]
    if affordable:
        return affordable[-1]
    smallest = min(sellable, key=lambda p: p["price"])
    rate = smallest["price"] / smallest["clips"]
    clips = max(1, int(b // rate))
    return {"id": "mini", "clips": clips, "price": round(clips * rate),
            "name_th": f"ย่อขนาด {clips} คลิป", "name_en": f"right-sized {clips} clips",
            "primary": False}


def sample_for(item: dict) -> str:
    blob = f"{item.get('title','')} {item.get('text','')}".lower()
    if any(t in blob for t in ("product", "shop", "sale", "promo", "advert", "launch")):
        return "sample_product_45s.mp4 — a 45s product-sales cut (self-produced)"
    if any(t in blob for t in ("image", "photo", "still", "slideshow", "narration")):
        return "sample_still_30s.mp4 — stills + Thai narration + captions (self-produced)"
    return "sample_promo_20s.mp4 — a 20s vertical promo (self-produced)"


def draft_text(item: dict, pkg: dict, packs: dict, samples: list[str]) -> str:
    thai = bool(THAI.search(f"{item.get('title','')} {item.get('text','')}"))
    headline = item["title"].strip()
    budget = item.get("budget_text") or "not stated"
    if thai:
        return (
            f"“{headline}” — ตัดให้พร้อมโพสต์ได้ครับ\n\n"
            f"ได้คลิปแนวตั้ง 9:16 ยาว 30–60 วินาที {packs['scope_th']} "
            f"แก้ไขได้ {packs['revisions']} ครั้ง/คลิป\n"
            f"{('แพ็ก ' + pkg['id']) if pkg['id'] != 'mini' else 'ย่อขนาดให้พอดีงบ'}: "
            f"{pkg['clips']} คลิป {pkg['price']} บาท · ส่งใน {packs['turnaround']}\n"
            f"ตัวอย่างฝีมือ (ผมทำเอง ไม่ใช่งานลูกค้า): {PORTFOLIO}\n\n"
            f"ทำตัวอย่าง 20 วินาที (มีลายน้ำ) ให้ดูก่อน ไม่ต้องจ่ายก่อน — ส่งไฟล์ต้นฉบับมาได้เลยครับ\n"
        )
    return (
        f"“{headline}” — that is the cut I do, ready to post.\n\n"
        f"You get vertical 9:16 clips, 30-60s: {packs['scope_en_short']}, "
        f"{packs['revisions']} revision rounds per clip.\n"
        f"{('Pack ' + pkg['id']) if pkg['id'] != 'mini' else 'Right-sized to your budget'}: "
        f"{pkg['clips']} clips, {pkg['price']} THB, delivered in "
        f"{packs.get('turnaround_en', '')}.\n"
        f"Samples (mine, produced to show the craft — not client work): {PORTFOLIO}\n\n"
        f"I can cut a 20-second watermarked sample before you pay anything. Send the footage.\n"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--rebuild", action="store_true",
                    help="discard stored drafts and rebuild the top N with the current rules")
    a = ap.parse_args()
    packs = load(os.path.join(ROOT, "content", "packages.json"), {})
    index_path = os.path.join(OUTDIR, "index.json")
    index = load(index_path, {"drafts": []})

    if a.rebuild:
        # Old drafts can quote a pack or a promise the current rules forbid;
        # rebuild from the store rather than letting a stale file be sent.
        for f in glob.glob(os.path.join(OUTDIR, "*.md")):
            os.remove(f)
        index = {"drafts": [], "skipped": []}

    if a.report:
        drafts = index["drafts"]
        print(f"drafts stored : {len(drafts)}")
        print(f"status        : " + ", ".join(
            f"{k}={sum(1 for d in drafts if d['status'] == k)}"
            for k in sorted({d["status"] for d in drafts})) if drafts else "status        : -")
        print(f"sent by agent : 0  (this program has no send path)")
        return 0

    db = load(PROSPECTS, {"items": []})
    open_items = []
    for i in db.get("items", []):
        if i.get("status") != "open":
            continue
        ok, why_not = fits_service(i)
        if ok:
            open_items.append(i)
        else:
            index.setdefault("skipped", []).append(
                {"prospect_id": i["id"], "url": i["url"], "reason": why_not})
    scored = sorted(((score(i), i) for i in open_items), key=lambda t: -t[0][0])
    done = {d["prospect_id"] for d in index["drafts"]}
    made = 0
    os.makedirs(OUTDIR, exist_ok=True)
    for (sc, why), item in scored:
        if made >= a.top:
            break
        if item["id"] in done:
            continue
        pkg = pick_package(budget_thb(item.get("budget_text", "")), packs["packages"])
        samples = [sample_for(item)]
        body = draft_text(item, pkg, packs, samples)
        path = os.path.join(OUTDIR, f"{item['id']}.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"<!-- prospect: {item['url']} | source: {item['source']} | "
                     f"score {sc}/100 | their budget: {item.get('budget_text') or 'not stated'} | "
                     f"status: draft -->\n\n{body}")
        index["drafts"].append({
            "prospect_id": item["id"], "prospect_url": item["url"], "source": item["source"],
            "title": item["title"][:160], "score": sc, "why": why, "package": pkg["id"],
            "price": pkg["price"], "sample": samples[0], "status": "draft",
            "file": os.path.relpath(path, ROOT), "sent_at": None,
        })
        made += 1
        print(f"{sc:>3}/100  pack {pkg['id']}  {item['title'][:60]}")
    index["updated_at"] = __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime())
    with open(index_path, "w", encoding="utf-8") as fh:
        json.dump(index, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"\n{made} new draft(s); total {len(index['drafts'])}; nothing was sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
