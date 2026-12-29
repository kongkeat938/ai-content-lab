#!/usr/bin/env python3
"""A mural spec that cannot be rendered, or that would burn a 45-minute 4K build, FAILS.

`pcsev-af.yml` builds whatever `content/af_longform/*/spec.json` the picker returns and
the queue had run dry on 2026-12-22 (three red runs: "no mural story queued"). A spec is
also the only input the build trusts -- a typo in a licence field or an empty section
costs a full render on a runner before anyone notices, so the cheap check runs first.

The sweep never hardcodes the set: every spec on disk is read, and the rules are proved
by feeding deliberately broken specs through the same function.

    python3 scripts/test_af_longform_specs.py
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SPECS = os.path.join(ROOT, "content", "af_longform", "*", "spec.json")
MANIFEST = os.path.join(ROOT, "content", "ch4_publish.json")
MIN_SECTIONS = 12
MIN_TEXT = 120
# A queue of one is dry after the next build; the alarm must fire a day early, not at 02:17Z.
MIN_QUEUE = 2
# Measured 2026-12-22: ramakien_10's 5,437 Thai characters became 378 s of audio
# (6.3 min) through gTTS, the only provider a GitHub runner can reach -- 14.4
# chars/s. The 14-minute target had been computed against edge-tts, which speaks at
# about 7 chars/s but is refused from runner IPs, so the same script renders at half
# the length there. qa_gate blocks anything under 8 min and the band a listener stays
# in starts at 10, so a queued spec must carry enough narration to clear 10 min at
# the FASTER measured pace.
CHARS_PER_SEC = 14.4
# 8 min is where qa_gate blocks; the margin keeps a render from landing on the line.
MIN_MINUTES = 8.5
# qa_gate refuses a spoken hook outside 2-30 s, and af_longform_build reports section 1's
# measured length as that hook. The slowest pace measured on a real render (ramakien_11:
# 475 chars -> 54.3 s) is 8.7 chars/s, so a first section over ~260 chars is blocked after
# the whole 45-minute render -- ramakien_11 was, on 2026-12-22.
HOOK_MAX_SEC = 30.0
SLOWEST_CHARS_PER_SEC = 8.7
HOOK_MAX_CHARS = int(HOOK_MAX_SEC * SLOWEST_CHARS_PER_SEC)
MAX_TITLE = 95
LATIN_OK = {"PCSEV"}
# The gallery the channel is about: the Ramakien murals of the Temple of the Emerald Buddha.
# Measured 2026-12-24: ramakien_13 carried Bangkok Wat Pho photographs under a title about
# Thotsakan, and the review gate refused it at publish time -- after a 45-minute render and a
# 1.5 GB download. A picture that names a different temple is a defect at spec time.
# Measured 2026-12-29: the 164 Latin-titled "Ramakien Murals" photographs of the Photo Dharma
# set were all in use, so the queue went dry while Commons still held 154 Thai-titled frames of
# the SAME gallery ("จิตรกรรมรามเกียรติ์ วัดพระแก้ว (N).jpg", CC BY-SA 4.0). A guard that reads only
# the Latin name refuses the largest remaining source of the wall it is protecting.
GALLERY = re.compile(r"ramakien|wat ?phra ?kaew|watphrakeaw|จิตรกรรมรามเกียรติ์|วัดพระแก้ว", re.I)
# A title that names a character promises a picture of that character; the reviewer asks the
# video to show what its title says. The pool is labelled in Latin, so the match is explicit.
CHARACTERS = {
    "ทศกัณฐ์": ("thotsakan", "thotsaphon", "dasakantha", "ravana"),
    "หนุมาน": ("hanuman",),
    "พระราม": ("rama",),
    "สีดา": ("sida", "sita"),
    "พิเภก": ("phipek", "vibhishana"),
    "สุครีพ": ("sukhrip", "sugriva"),
}

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


def _latin(text: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-z]{2,}", text) if w not in LATIN_OK]


def queue_problems(unbuilt: list[str]) -> list[str]:
    """A queue shorter than MIN_QUEUE is the next red build, seen a day early."""
    if len(unbuilt) >= MIN_QUEUE:
        return []
    return [f"only {len(unbuilt)} unbuilt spec(s): pcsev-af builds one a day, so the queue runs "
            f"dry after the next build -- write content/af_longform/<episode>/spec.json now"]


def problems(spec: dict, name: str, published: bool) -> list[str]:
    out: list[str] = []
    title = spec.get("title") or ""
    if not title:
        out.append(f"{name}: no title")
    elif len(title) > MAX_TITLE:
        out.append(f"{name}: title is {len(title)} chars (max {MAX_TITLE})")
    # Specs 01-07 shipped before the field existed; only the queue must carry it.
    if not published and spec.get("engine") != "explainer":
        out.append(f"{name}: engine is {spec.get('engine')!r}, the rail renders 'explainer'")
    sections = spec.get("sections") or []
    if len(sections) < MIN_SECTIONS:
        out.append(f"{name}: {len(sections)} sections (min {MIN_SECTIONS})")
    # A published episode cannot be re-rendered, so only the queue is held to the
    # runtime a render will actually produce.
    if not published and sections:
        chars = sum(len((s.get("text") or "").strip()) for s in sections)
        minutes = chars / CHARS_PER_SEC / 60
        if minutes < MIN_MINUTES:
            out.append(f"{name}: narration is {chars} chars = {minutes:.1f} min at the measured "
                       f"{CHARS_PER_SEC} chars/s (gTTS), needs {int(MIN_MINUTES * 60 * CHARS_PER_SEC)} "
                       f"chars for the {MIN_MINUTES}-min band floor; the render would be blocked")
        first = len((sections[0].get("text") or "").strip())
        if first > HOOK_MAX_CHARS:
            out.append(f"{name}: first section is {first} chars = {first / SLOWEST_CHARS_PER_SEC:.0f}s "
                       f"spoken at the slowest measured pace ({SLOWEST_CHARS_PER_SEC} chars/s), over "
                       f"qa_gate's {HOOK_MAX_SEC:.0f}s hook limit; the receipt reports section 1 as the "
                       f"hook, so the publish would be blocked")
    seen: dict[str, str] = {}
    for n, sec in enumerate(sections, 1):
        caption = (sec.get("caption") or "").strip()
        text = (sec.get("text") or "").strip()
        if not caption:
            out.append(f"{name}#{n}: no caption")
        if len(text) < MIN_TEXT:
            out.append(f"{name}#{n}: text is {len(text)} chars (min {MIN_TEXT})")
        bad = [] if published else _latin(text)
        if bad:
            out.append(f"{name}#{n}: Latin letters in the narration: {bad[:3]}")
        images = sec.get("images") or []
        if not images:
            out.append(f"{name}#{n}: no image")
        for img in images:
            for key in ("title", "license", "artist", "page"):
                if not (img.get(key) or "").strip():
                    out.append(f"{name}#{n}: image has no {key}")
            if not str(img.get("url") or "").startswith("http"):
                out.append(f"{name}#{n}: image url is not http")
            # A published episode cannot be re-rendered, so only the queue is held to
            # "one picture per sentence" (ramakien_03 shipped with a repeat).
            if not published:
                t = img.get("title") or ""
                if t in seen:
                    out.append(f"{name}#{n}: image repeats {t} (already in {seen[t]})")
                seen[t] = f"section {n}"
                if t and not GALLERY.search(t):
                    out.append(f"{name}#{n}: image {t!r} is not from the Ramakien gallery "
                               f"(Wat Phra Kaew) -- the review gate refuses a mismatched subject")
    if not published:
        # A title that names a character promises a picture of that character in the footage.
        for thai, latin in CHARACTERS.items():
            if thai not in (spec.get("title") or ""):
                continue
            titles = [(im.get("title") or "").lower() for sec in sections
                      for im in (sec.get("images") or [])]
            if not any(alias in t for t in titles for alias in latin):
                out.append(f"{name}: the title names {thai}, but no image title names "
                           f"{'/'.join(latin[:2])}; the reviewer refuses footage that does not "
                           f"show the subject")
    return out


def main() -> int:
    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    published_titles = {v.get("title") for v in manifest.get("videos", []) if v.get("title")}
    published_dirs = {v.get("content") for v in manifest.get("videos", []) if v.get("content")}

    specs = sorted(glob.glob(SPECS))
    check(bool(specs), f"found {len(specs)} mural spec(s)")
    titles: dict[str, str] = {}
    for path in specs:
        rel = os.path.relpath(path, ROOT)
        name = os.path.dirname(rel)
        spec = json.load(open(path, encoding="utf-8"))
        published = rel.startswith("content/af_longform/") and \
            os.path.dirname(rel) in published_dirs
        bad = problems(spec, name, published)
        if spec.get("title") in titles:
            bad.append(f"{name}: title duplicates {titles[spec['title']]} -- one live title, one video")
        titles[spec.get("title", "")] = name
        if not published and spec.get("title") in published_titles:
            bad.append(f"{name}: title already published -- a set is never rebuilt")
        check(not bad, f"{name}: {len(spec.get('sections') or [])} sections render-ready"
              + ("" if not bad else " -- " + "; ".join(bad[:3])))

    # The build picks the next spec that has no manifest row yet; an empty queue is a red build
    # after a zero-second failure. Measured 2026-12-22 (three red runs) and 2026-12-23 (five),
    # because nothing produced specs. The alarm belongs here, a day before the build finds out.
    #
    # One spec is not a queue: pcsev-af builds one a day, so a queue of one is dry the moment
    # the build records its manifest row and the next 02:17Z run dies -- measured 2026-12-22,
    # 12-23, 12-27 (five red runs) and 12-28, each time because exactly one spec was left.
    unbuilt = [p for p in specs if os.path.dirname(os.path.relpath(p, ROOT)) not in published_dirs]
    qbad = queue_problems(unbuilt)
    check(not qbad, f"the queue holds {len(unbuilt)} unbuilt spec(s), floor {MIN_QUEUE}"
          + ("" if not qbad else " -- " + "; ".join(qbad)))

    # The rules must be able to FAIL. Three deliberate breaks, same function.
    # MIN_SECTIONS sections must together clear MIN_MINUTES at the measured pace.
    # The first section is the spoken hook, so it must be short; the rest carry the runtime.
    hook_text = "ก" * 200
    rest = int((MIN_MINUTES * 60 * CHARS_PER_SEC - len(hook_text)) / (MIN_SECTIONS - 1)) + 1
    good = {"title": "ทดสอบ", "engine": "explainer",
            "sections": [{"caption": "ก", "text": hook_text if n == 0 else "ก" * rest,
                          "images": [{"title": f"File:0{n:02d} Ramakien Murals (9149{n}).jpg",
                                      "license": "CC BY 2.0",
                                      "artist": "x", "page": "https://x", "url": "https://x"}]}
                         for n in range(MIN_SECTIONS)]}
    check(not problems(good, "fixture", False), "a clean fixture passes")
    short_runtime = json.loads(json.dumps(good))
    for sec in short_runtime["sections"]:
        sec["text"] = sec["text"][:200]
    check(any("min at the measured" in p for p in problems(short_runtime, "fixture", False)),
          "a script too short to reach the length gate is caught before the render")
    long_hook = json.loads(json.dumps(good))
    long_hook["sections"][0]["text"] = "ก" * (HOOK_MAX_CHARS + 200)
    check(queue_problems([]) and queue_problems(unbuilt[:1]),
          "a queue with one spec left is caught a day before the build runs dry")
    check(not queue_problems(["a", "b"]), "two unbuilt specs pass the queue floor")
    check(any("hook limit" in p for p in problems(long_hook, "fixture", False)),
          "a first section too long to be a hook is caught before the render")
    broken = json.loads(json.dumps(good))
    broken["sections"][1]["images"][0]["title"] = "File:000 Ramakien Murals (91490).jpg"
    check(any("repeats" in p for p in problems(broken, "fixture", False)),
          "a repeated picture is caught")
    broken = json.loads(json.dumps(good))
    broken["sections"][2]["text"] = "สั้น"
    check(any("chars" in p for p in problems(broken, "fixture", False)),
          "a short section is caught")
    broken = json.loads(json.dumps(good))
    broken["sections"][3]["images"][0]["license"] = ""
    check(any("no license" in p for p in problems(broken, "fixture", False)),
          "a missing licence is caught")
    broken = json.loads(json.dumps(good))
    broken["sections"][2]["images"][0]["title"] = "File:Bangkok Wat Pho ovedc A 13.jpg"
    check(any("not from the Ramakien gallery" in p for p in problems(broken, "fixture", False)),
          "a picture of a different temple is caught before the render")
    broken = json.loads(json.dumps(good))
    broken["title"] = "ทศกัณฐ์แปลว่าสิบเศียร ทำไมภาพเห็นหน้าเดียว"
    check(any("no image title names" in p for p in problems(broken, "fixture", False)),
          "a title that names a character needs a picture of that character")
    subject = json.loads(json.dumps(broken))
    subject["sections"][0]["images"][0]["title"] = "File:Thotsakan Ramakien Murals (9149138869).jpg"
    check(not [p for p in problems(subject, "fixture", False) if "no image title" in p],
          "one labelled picture of the subject satisfies the rule")
    broken = json.loads(json.dumps(good))
    broken["sections"][4]["text"] = "ข้อความที่มี Perspective ปนอยู่"
    check(any("Latin" in p for p in problems(broken, "fixture", False)),
          "Latin letters in the narration are caught")
    thai_gallery = json.loads(json.dumps(good))
    for sec in thai_gallery["sections"]:
        sec["images"][0]["title"] = "File:จิตรกรรมรามเกียรติ์ วัดพระแก้ว (6).jpg"
        sec["images"][0]["license"] = "CC BY-SA 4.0"
    check(not [p for p in problems(thai_gallery, "fixture", False) if "gallery" in p],
          "a Thai-titled frame of the same gallery is accepted, not refused for its language")
    thai_other = json.loads(json.dumps(thai_gallery))
    for sec in thai_other["sections"]:
        sec["images"][0]["title"] = "File:จิตรกรรมฝาผนัง วัดโพธิ์ (6).jpg"
    check(any("not from the Ramakien gallery" in p for p in problems(thai_other, "fixture", False)),
          "a Thai-titled frame of another temple is still refused")

    print()
    if failures:
        print(f"FAILED ({len(failures)} failures)")
        return 1
    print("PASS: every mural spec is render-ready and the rules can fail")
    return 0


if __name__ == "__main__":
    sys.exit(main())
