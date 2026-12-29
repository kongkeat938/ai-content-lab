#!/usr/bin/env python3
"""Generate a fresh dharma-before-sleep content set for the long-form rail.

The advisor panel's lever #1 is more 2-4 hour loopable long-form on the dharma
channel. `build_night.py` turns a directory of numbered `.txt` pieces into one
verified compilation, but the rail is only as good as the pieces it is handed,
and hand-writing a new set every week does not scale. This writes one.

It asks the free Gemini text model for a set of short narrated pieces on a theme,
keeps the ones that pass the same shape checks the Shorts generator uses (Thai
only, no digits, no emoji), and writes them as `NN_name.txt` so `build_night.py`
picks them up unchanged.

    python3 scripts/gen_night_scripts.py --theme "ปล่อยวางความกังวลเรื่องเงิน" \
        --out content/night_dharma_02 --count 8
    python3 scripts/gen_night_scripts.py --theme "..." --dry-run

Needs GEMINI_API_KEY. Free tier; gemini-3.5-flash-lite is the model that answers
on this key (measured 2026-11-05).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gemini_text  # noqa: E402 - one reader for a Gemini reply

# Free-tier models come and go; the first that answers wins.
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3-flash-preview"]

# The angles a sleep set walks through, in the order a listener should hear them:
# settle the body, release what was carried, then hand the mind to sleep. A set
# is generated one piece per angle so the compilation has a real arc rather than
# eight variations on the same thought.
ARC = [
    # K (2026-12-29): the clip opens with a story or tonight's specific suffering, never a
    # physical instruction -- the viewer is already in bed, so "put your hand on your belly"
    # opens a task instead of a tale. Relaxation moved to the tail of the clip.
    ("open", "เปิดคืนนี้ด้วยเรื่องเล่าเจาะจง: ทุกข์เฉพาะจุดหนึ่งของคืนนี้ หรือนิทานธรรมะ "
             "หรือกฎแห่งกรรม ให้เห็นคน เหตุ และผลชัด ๆ **ห้ามเปิดด้วยคำสั่งกายภาพ** "
             "(ห้ามวางมือ สูดลมหายใจ กำมือ คลายมือ) แล้วส่งต่อท่อนถัดไปด้วยประโยคสะพาน "
             "ไม่จบแบบปิดประเด็น"),
    ("karma", "กฎแห่งกรรม: การกระทำหนึ่งส่งผลต่อใจอย่างไร เล่าผ่านเรื่องของคนหนึ่งคน"),
    ("parable", "นิทานธรรมะสั้น ๆ ที่มีคน มีเหตุ มีผล แล้วค่อย ๆ คลายปมของเรื่อง"),
    ("letgo", "วางสิ่งที่ถือมาทั้งวัน ความกังวลและความผิดหวัง"),
    ("forgive", "ให้อภัยตัวเองในเรื่องที่ยังค้างใจ"),
    ("gratitude", "ขอบคุณสิ่งเล็ก ๆ ที่มีในวันนี้"),
    ("impermanence", "ทุกอย่างผ่านไป ไม่มีอะไรต้องยึดไว้"),
    ("metta", "ส่งความปรารถนาดีให้ตัวเอง แล้วค่อยแผ่ไปให้คนอื่น"),
    ("body", "ผ่อนคลายร่างกายทีละส่วน ตั้งแต่ศีรษะถึงปลายเท้า (ช่วงท้ายของคลิปเท่านั้น)"),
    ("breath", "ตามดูลมหายใจ ไม่บังคับ แค่รู้ตัวว่าหายใจ (ช่วงท้ายของคลิปเท่านั้น)"),
    ("sleep", "พาใจเข้านอนอย่างอ่อนโยน ปล่อยให้ง่วงได้เต็มที่"),
]

_FOREIGN = re.compile(
    r"[^\u0e00-\u0e7fA-Za-z0-9\s.,!?%\-–—:;()\u2018\u2019\u201c\u201d\u2026/&']")


def stages_for(count: int) -> list[tuple[str, str]]:
    """The arc a set of `count` pieces walks, ending on the closing angle.

    A set is not capped at one pass of the arc: measured 2026-12-24, eight pieces
    (~250 words) built an 11.7-minute file that was mostly music bed, and the audio
    gate refuses a bed longer than twice the narration -- so the rail could not build
    a 60- or 90-minute file at all. Longer sets cycle the body of the arc (open ..
    release) and always end on `sleep`, which is the piece that puts the mind down.
    """
    if count <= 0:
        raise ValueError("a set needs at least one piece")
    if count <= len(ARC):
        return ARC[:count]
    out: list[tuple[str, str]] = [ARC[0]]
    body = ARC[1:-1]                  # body .. release: the settling middle
    while len(out) < count - 1:
        out.extend(body)
    return out[:count - 1] + [ARC[-1]]


def learned(channel: str) -> dict:
    """Read content/insights/<channel>.json -- the themes and rules the analytics
    loop learned. Empty on any error, so generation never depends on it existing."""
    path = os.path.join(ROOT, "content", "insights", f"{channel}.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return {}


def theme_for(themes: list[str], used: int) -> str:
    """The theme for the (used+1)-th built set: rotate, never repeat in a row."""
    return themes[used % len(themes)]


def next_theme(themes: list[str]) -> str:
    """Rotate through the learned themes instead of always taking themes[0].

    Measured 2026-11-13: `--from-insights` always picked themes[0], so raising the
    long-form cadence would have shipped the same theme on every run -- the exact
    "repetitious content" shape the advisor panel warned about. The number of
    already-built auto sets (content/night_auto_*) is a run counter, so each new
    run advances to the next theme and the cycle only repeats once every len(themes)
    sets."""
    content = os.path.join(ROOT, "content")
    used = 0
    if os.path.isdir(content):
        used = sum(1 for d in os.listdir(content)
                   if d.startswith("night_auto_") and os.path.isdir(os.path.join(content, d)))
    return theme_for(themes, used)


THEME_FLOOR = 0.35


def theme_fit(theme: str, text: str) -> float:
    """Share of the theme's character trigrams that the piece actually carries.

    Measured 2026-12-27 on `ch1_auto_202652_g171` (theme "ดึงโทรศัพท์ออกห่างจากตัวคุณ"):
    the opening piece scored 100% and every later piece 15-21% -- the fixed sleep
    ARC took over and the set became a body-scan while the title stayed on the
    phone. The reviewer refused it ("ภาพและข้อความไม่ตรงกับหัวข้อ"). A piece that
    does not carry its theme is a piece that must be rewritten, not shipped.
    """
    def tris(t: str) -> set:
        t = re.sub(r"\s+", "", t or "")
        return {t[i:i + 3] for i in range(max(0, len(t) - 2))}

    want = tris(theme)
    if not want:
        return 1.0
    return len(want & tris(text)) / len(want)


def prompt_for(theme: str, angle: str, want: str, rules: list[str] | None = None) -> str:
    rule_block = ""
    if rules:
        rule_block = ("\n\nกฎที่เรียนรู้จากคลิปยาวที่ทำผลงานดี/แย่ของช่องนี้ (ต้องทำตาม):\n- "
                      + "\n- ".join(rules))
    # Retention lever (measured 2026-11-18): dharma's 120-min curve holds 97.9% at
    # 1:12 then collapses to 28.4% by 2:24 -- 71% leave inside the first piece, at
    # the point the concrete opening gives way to abstract narration. The fix the
    # panel named is to keep a doable micro-action running through the whole first
    # piece and bridge into the next, so the mind is never given a "we are done,
    # you may leave" beat. No closing line, no "เอาล่ะครับ ต่อไป", no silence.
    is_open = angle.startswith("open") or angle.startswith("first")
    bridge = ("\n- นี่คือท่อนแรก: ห้ามเปิดด้วยคำสั่งกายภาพเด็ดขาด (ห้าม 'วางมือ' 'สูดลมหายใจ' "
              "'หายใจเข้าลึก' 'กำหนดลมหายใจ' 'กำมือ' 'คลายมือ' ในยี่สิบประโยคแรก) ให้เปิดด้วย "
              "เรื่องเล่าหรือทุกข์เฉพาะจุดของคืนนี้ แล้วจบด้วยประโยคสะพานที่ชวนไปต่อ "
              "(เช่น 'เรื่องนี้ยังไม่จบ ค่อย ๆ ไปต่อด้วยกัน') เพื่อไหลเข้าท่อนถัดไปแบบไร้รอยต่อ"
              if is_open else
              "\n- เปิดท่อนด้วยการรับช่วงจากท่อนก่อนหน้าทันที ห้ามเกริ่น ห้ามทักทายซ้ำ "
              "และอย่าจบแบบปิดประเด็น\n"
              "- ถ้าเป็นท่อนสุดท้าย ให้ค่อย ๆ พาผ่อนคลายร่างกายและลมหายใจเป็นจังหวะช้า ๆ "
              "ตรงนี้คือที่เดียวของคลิปที่ให้คำสั่งกายภาพได้")
    return f"""คุณคือผู้เขียนบทบรรยาย "ธรรมะก่อนนอน" ภาษาไทย ให้ช่อง ธรรมะข้างหมอน — ธรรมะก่อนนอน
กลุ่มเป้าหมาย: คนไทยที่นอนไม่หลับ เครียด คิดมากตอนกลางคืน

ธีมของชุดนี้: "{theme}"
ท่อนนี้รับผิดชอบช่วง: {angle} ({want}){rule_block}

เขียนบทบรรยาย 1 ท่อน รูปแบบบรรทัดละหนึ่งวลีสั้น ๆ (เหมือนกวี) เว้นบรรทัดว่างระหว่างจังหวะ
ความยาว 22-28 บรรทัด **ห้ามเกิน 28 บรรทัดเด็ดขาด** (นับเฉพาะบรรทัดที่มีข้อความ)
โทน: นุ่มนวล ปลอบโยน ชวนให้ผ่อนคลาย ห้ามเทศนา ห้ามตัดสิน
ถ้าเป็นท่อนสุดท้ายของชุด ให้พาใจเข้านอนและปิดอย่างอ่อนโยน

กติกาเด็ดขาด:
- ห้ามใช้เลขอารบิกหรือเลขไทย ให้เขียนเป็นคำเสมอ
- ไม่มี emoji ไม่มี markdown ไม่มีหัวข้อ ไม่มีเครื่องหมายคำพูดครอบ
- ภาษาไทยล้วน
- ตอบเป็นข้อความบรรยายเท่านั้น ไม่ต้องมีคำอธิบาย

แกนเนื้อหา (K, 2026-12-29): เลือกอย่างใดอย่างหนึ่งและเล่าให้จบในท่อนนี้
- นิทานธรรมะ (เรื่องเล่าที่มีคน มีเหตุ มีผล) หรือ
- กฎแห่งกรรม (การกระทำหนึ่งส่งผลอย่างไรกับชีวิต) หรือ
- แก้ทุกข์เฉพาะจุดของคืนนี้ (ความทุกข์หนึ่งอย่างที่คนฟังกำลังแบกอยู่จริง ๆ)

กติกากันคนออกกลางทาง (สำคัญที่สุด):
- ห้ามเปิดด้วยการทวนปัญหากว้าง ๆ หรือคำคมลอย ๆ ให้เริ่มจากเรื่องเล่าหรือทุกข์เฉพาะจุดทันที
- ห้ามเทศนาเป็นข้อ ๆ และห้ามใช้คำที่ขัดเป้าหมายการนอน เช่น "หลับช้า" "ตื่นง่าย"
- ความยาวรวมของชุดเป้าหมาย 25-40 นาที ตัวเลขที่นาทีในชื่อคลิปต้องมาจากความยาวไฟล์จริง
  (ffprobe) เท่านั้น ห้ามกะเอง{bridge}
- ห้ามจบด้วยบรรทัดที่ทำให้รู้สึกว่า "จบแล้ว" (เช่น สรุป สั่งลา ขอบคุณที่ฟัง) ในท่อนที่ไม่ใช่ท่อนสุดท้าย

กติกาหัวข้อ (สำคัญที่สุด):
- ทุกท่อนต้องเอ่ยถึงหัวข้อของชุดนี้อย่างน้อยหนึ่งครั้ง ด้วยถ้อยคำเดียวกับหัวข้อ
  (ห้ามเปลี่ยนเรื่องไปพูดเรื่องอื่นจนหัวข้อหายไป) แล้วค่อยเชื่อมเข้ากับ {want}"""


def ask(key: str, prompt: str) -> str:
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    last = "no model answered"
    for model in MODELS:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{model}:generateContent?key={key}")
        req = urllib.request.Request(url, data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as fh:
                return gemini_text.text_of(json.load(fh))
        except urllib.error.HTTPError as e:
            last = f"{model} HTTP {e.code}"
        except Exception as e:  # noqa: BLE001
            last = f"{model} {type(e).__name__}"
        time.sleep(2)
    raise RuntimeError(last)


def valid(text: str) -> tuple:
    """(ok, reason). The same gates the Shorts pool uses: Thai only, no digits."""
    if not text:
        return False, "empty"
    if re.search(r"[0-9๐-๙]", text):
        return False, "has digits"
    if _FOREIGN.search(text):
        return False, "foreign script"
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 12:
        return False, f"too short ({len(lines)} lines)"
    if len(lines) > 40:
        return False, f"too long ({len(lines)} lines)"
    return True, "ok"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--theme", default="", help="the set's theme, in Thai (or use --from-insights)")
    ap.add_argument("--out", required=True, help="output directory (content/night_XX)")
    ap.add_argument("--count", type=int, default=len(ARC),
                    help=f"how many pieces (default {len(ARC)}, one per arc stage); more "
                         "than one pass cycles the body and still ends on the closing angle")
    ap.add_argument("--channel", default="dharma",
                    help="which insights file to learn from (dharma/ch2/...)")
    ap.add_argument("--from-insights", action="store_true",
                    help="take the theme from the analytics-learned insights if one is "
                         "available, instead of the hardcoded weekly list")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        raise SystemExit("Set GEMINI_API_KEY.")

    ins = learned(a.channel)
    rules = [r for r in ins.get("rules", []) if isinstance(r, str)][:3]
    if a.from_insights and not a.theme:
        themes = [t for t in ins.get("themes", []) if isinstance(t, str)]
        if themes:
            a.theme = next_theme(themes)
            print(f"theme learned from {a.channel} analytics: {a.theme}")
    if not a.theme:
        raise SystemExit("no theme: pass --theme, or --from-insights with a learned theme")
    if rules:
        print(f"applying {len(rules)} rules learned from the channel's long-form review")

    stages = stages_for(a.count)
    pieces, skipped = [], []
    for i, (name, want) in enumerate(stages, 1):
        text, reason = "", "no attempt"
        # Retry: a piece that fails the shape gate must not be silently dropped.
        # Measured 2026-11-09: a set shipped without its 01_open because one
        # response tripped the gate and was skipped -- the cold open is the exact
        # lever the decision named, so a silent drop disarms the fix.
        for attempt in range(3):
            cand = ask(key, prompt_for(a.theme, name, want, rules))
            ok, reason = valid(cand)
            if ok:
                fit = theme_fit(a.theme, cand)
                if fit < THEME_FLOOR:
                    ok, reason = False, (f"theme fit {fit:.0%} "
                                         f"(floor {THEME_FLOOR:.0%})")
                else:
                    text = cand
                    break
            time.sleep(2)
        if not text:
            skipped.append((name, reason))
            print(f"  {i:02d}_{name}: SKIP after 3 tries ({reason})", flush=True)
            continue
        pieces.append((f"{i:02d}_{name}", text))
        n = len([ln for ln in text.splitlines() if ln.strip()])
        print(f"  {i:02d}_{name}: {n} lines", flush=True)

    if a.dry_run:
        for name, text in pieces:
            print(f"\n===== {name} =====\n{text}")
        return 0

    # A set missing its opening (or any stage) would build a shorter talk than the
    # arc intends and, under a --minutes floor, get looped twice. Fail loudly
    # instead of writing a partial set -- the caller can regenerate.
    if len(pieces) != len(stages):
        missing = len(stages) - len(pieces)
        raise SystemExit(
            f"could not generate {missing} of {len(stages)} pieces after retries; "
            f"refusing to write a partial set to {a.out} (skipped: {skipped})")

    os.makedirs(a.out, exist_ok=True)
    for name, text in pieces:
        with open(os.path.join(a.out, name + ".txt"), "w", encoding="utf-8") as fh:
            fh.write(text.rstrip() + "\n")
    print(f"wrote {len(pieces)} pieces to {a.out}"
          + (f" (skipped {len(skipped)})" if skipped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
