#!/usr/bin/env python3
"""gm -- Gemini as ak's standing second pair of eyes, never the judge.

K, 2027-01-02: "ต่อไปให้ gemini(gm) ช่วยวางแผน แก้ไข และพัฒนา ให้ทุกงานด้วยนะ". So every job here
can ask gm for a plan, a critique, or a diagnosis. What gm may NOT do is decide: a verdict has to
come from a measurement that can fail (AGENTS.md), so a publish path never imports this module and
`test_gm.py` fails if one does.

The question always travels with a measured facts pack built from the repository (watch-hours
sample, the active channels, the gates in force), so gm reasons about our numbers instead of
inventing them. Output shape requested: action | number it must move | how to falsify | effort.

    python3 scripts/gm.py ask "next lever to reach 4,000 watch-hours?"
    python3 scripts/gm.py review scripts/script_dup_guard.py
    exit 0 answer, 2 BLIND (no key, no model, no facts)
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

import channel_scope

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NOTES = os.path.join(ROOT, "agent", "gm_notes")
TASKS = os.path.join(ROOT, "agent", "tasks")
DAILY_CAP = 24          # free tier is a daily quota: a cap makes the 429 a decision, not a surprise

# gemini-3.1-pro has a 0-token free quota (measured 2027-01-02: 429 on the first call) and
# gemini-2.5-flash answers 404 for new keys. Without thinkingBudget 0 the model spends the whole
# output budget thinking and returns 300 characters, so both settings are load-bearing.
MODEL = "gemini-3.5-flash"
FALLBACKS = ("gemini-flash-latest", "gemini-flash-lite-latest")

SYSTEM = """You are gm, a Thai YouTube growth analyst and engineering reviewer. ak (the agent that
runs this repository) measures everything live and makes the decision; you propose. Rules:
- Use ONLY the measured facts provided. If a fact you need is missing, say "ไม่มีข้อมูล" instead of guessing.
- Answer in Thai, compact. For each action give: 1) action in one line, 2) the number it must move
  and to what value, 3) the cheapest measurement that would prove it wrong and how many days it takes,
  4) effort in hours and whether a human must be at a browser.
- Rank by watch-hours gained per hour of work. Name where you think ak's reasoning is wrong."""


def facts() -> str:
    """A compact, measured digest: no estimates, only what the repository recorded."""
    out = []
    try:
        wh = json.load(open(os.path.join(ROOT, "docs", "watch_hours.json"), encoding="utf-8"))
        sample = (wh.get("samples") or [])[-1]
        per = "; ".join(f"{k}: views {v.get('views')} , long-form h {round(v.get('longform_watch_hours', 0), 1)}"
                        for k, v in (sample.get("channels") or {}).items()
                        if k in (channel_scope.active() or []))
        out.append(f"watch-hours {sample.get('days')}d to {sample.get('end')}: {per}")
    except (OSError, ValueError, IndexError):
        pass
    try:
        scope = json.load(open(os.path.join(ROOT, "content", "CHANNELS_ACTIVE.json"), encoding="utf-8"))
        out.append(f"active channels: {', '.join(scope.get('active') or [])} "
                   f"(retired: {', '.join((scope.get('retired') or {}).keys()) or 'none'})")
    except (OSError, ValueError):
        pass
    try:
        split = json.load(open(os.path.join(ROOT, "docs", "longform_split_2027-01-02.json"),
                               encoding="utf-8"))
        per = "; ".join(f"{k}: {v['longform_views']} long-form views, {v['longform_hours']} h, "
                        f"AVD {v['avd_seconds']}s" for k, v in split["channels"].items())
        out.append("long-form only, " + str(split["window"]["days"]) + "d: " + per
                   + " -- NEVER divide long-form hours by total views: total views include Shorts")
    except (OSError, ValueError, KeyError):
        pass
    plan = os.path.join(ROOT, "docs", "MONEY-PLAN-2026-12-28.md")
    if os.path.exists(plan):
        heads = [ln.strip() for ln in open(plan, encoding="utf-8") if ln.startswith(("## ", "⇒", "- **"))]
        out.append("money plan, in force: " + " | ".join(heads[:6])[:900])
    return "\n".join(out)


def ask(prompt: str, facts_text: str, out_tokens: int = 2500) -> str:
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise SystemExit("BLIND: no GEMINI_API_KEY")
    if not facts_text.strip():
        raise SystemExit("BLIND: the facts pack is empty -- gm would answer from imagination")
    body = {"contents": [{"parts": [{"text": SYSTEM + "\n\n== MEASURED FACTS ==\n" + facts_text
                                            + "\n\n== QUESTION ==\n" + prompt}]}],
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": out_tokens,
                                 "thinkingConfig": {"thinkingBudget": 0}}}
    last = ""
    for model in (MODEL, *FALLBACKS):
        for attempt in range(3):
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            try:
                d = json.load(urllib.request.urlopen(req, timeout=240))
                c = d["candidates"][0]
                text = "".join(p.get("text", "") for p in c["content"]["parts"])
                if text.strip():
                    return text, model
                last = f"{model}: empty answer"
            except urllib.error.HTTPError as e:
                last = f"{model}: HTTP {e.code}"
                if e.code in (429, 500, 503):
                    time.sleep(4)
                    continue
                break
            except Exception as e:  # timeouts, DNS, TLS
                last = f"{model}: {type(e).__name__}"
                time.sleep(4)
    raise SystemExit(f"BLIND: no model answered -- {last}")


def record(kind: str, prompt: str, answer: str, model: str) -> str:
    os.makedirs(NOTES, exist_ok=True)
    day = time.strftime("%Y-%m-%d")
    path = os.path.join(NOTES, f"{day}.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kind": kind,
                            "model": model, "prompt": prompt, "answer": answer},
                           ensure_ascii=False) + "\n")
    return path


def spent_today() -> int:
    path = os.path.join(NOTES, time.strftime("%Y-%m-%d") + ".jsonl")
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as f:
        return sum(1 for ln in f if ln.strip())


TASK_TEMPLATE = """# {title}

- at: {at}
- gm model: {model}

## 1. Plan (gm)
{plan}

## 2. Decision (ak)
- what was accepted:
- what was rejected, and the number that rejected it:

## 3. Verify (must carry a measured number)
- measurement:
- result:
"""


def write_task(title: str, plan: str, model: str) -> str:
    """One record per job, so 'gm helped' is checkable instead of claimed."""
    os.makedirs(TASKS, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower())[:60].strip("-") or "task"
    path = os.path.join(TASKS, f"{time.strftime('%Y-%m-%d')}-{slug}.md")
    if os.path.exists(path):
        base, n = path[:-3], 2
        while os.path.exists(f"{base}-{n}.md"):
            n += 1
        path = f"{base}-{n}.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write(TASK_TEMPLATE.format(title=title, at=time.strftime("%Y-%m-%d %H:%M %z"),
                                     model=model, plan=plan.strip()))
    return path


def task_problems(path: str) -> list:
    """A task record that has no decision or no measured result is a claim, not a record."""
    text = open(path, encoding="utf-8").read()
    out = []
    for needle, label in (("## 1. Plan (gm)", "no gm plan"),
                          ("## 2. Decision (ak)", "no decision"),
                          ("## 3. Verify", "no verify section")):
        if needle not in text:
            out.append(label)
    tail = text.split("## 3. Verify", 1)[-1]
    for line in tail.splitlines():
        if line.strip().startswith("- result:"):
            value = line.split(":", 1)[1].strip()
            if not value or not re.search(r"\d", value):
                out.append("the result carries no measured number")
    if "- result:" not in tail:
        out.append("no result line")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["ask", "review", "facts", "task", "spent"])
    ap.add_argument("subject", nargs="?", default="")
    ap.add_argument("--facts-file", help="extra context appended to the facts pack")
    ap.add_argument("--tokens", type=int, default=2500)
    a = ap.parse_args(argv)

    f = facts()
    if a.cmd == "facts":
        print(f or "BLIND: nothing measured to show")
        return 0 if f.strip() else 2
    if a.cmd == "spent":
        print(f"{spent_today()}/{DAILY_CAP} gm calls today")
        return 0
    if a.cmd == "review":
        if not os.path.exists(a.subject):
            print(f"BLIND: no such file {a.subject}", file=sys.stderr)
            return 2
        code = open(a.subject, encoding="utf-8").read()[:12000]
        prompt = (f"วิจารณ์โค้ดนี้แบบหาที่ผิด: bug จริง, guard ที่ FAIL ไม่ได้, ตัวเลขที่ฮาร์ดโค้ดทั้งที่ควรวัด, "
                  f"และข้อความที่โกหกผู้อ่าน. เสนอเฉพาะสิ่งที่แก้แล้ววัดผลได้\n\n```\n{code}\n```")
    elif a.cmd == "task":
        title = a.subject.strip() or "untitled task"
        prompt = (f"งานที่ ak กำลังจะทำ: {title}\n\nช่วยวางแผนแบบที่วัดผลได้: แต่ละข้อบอก (1) ทำอะไร "
                  f"(2) ตัวเลขไหนต้องขยับเป็นเท่าไร (3) วัดอะไรจึงจะพิสูจน์ว่าคิดผิด ภายในกี่วัน "
                  f"(4) ใช้เวลากี่ชั่วโมง และต้องมีคนอยู่หน้าเบราว์เซอร์ไหม เรียงตาม (watch-hours ที่ได้) "
                  f"ต่อชั่วโมงงาน. ระบุด้วยว่า ak คิดผิดตรงไหน. เขียนให้สั้น ใช้ได้จริงกับ 2 ช่องนี้เท่านั้น")
    else:
        prompt = a.subject or sys.stdin.read()
        if not prompt.strip():
            print("BLIND: nothing to ask", file=sys.stderr)
            return 2
    if a.facts_file and os.path.exists(a.facts_file):
        f += "\n" + open(a.facts_file, encoding="utf-8").read()[:4000]

    if spent_today() >= DAILY_CAP:
        print(f"BLIND: {spent_today()} gm calls today, cap {DAILY_CAP} (the free tier is a daily "
              f"quota; reuse the notes in agent/gm_notes instead of asking again)", file=sys.stderr)
        return 2

    answer, model = ask(prompt, f, a.tokens)
    path = record(a.cmd, prompt, answer, model)
    print(answer)
    print(f"\n-- gm ({model}); kept in {os.path.relpath(path, ROOT)}", file=sys.stderr)
    if a.cmd == "task":
        t = write_task(a.subject or "untitled task", answer, model)
        print(f"-- task record: {os.path.relpath(t, ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
