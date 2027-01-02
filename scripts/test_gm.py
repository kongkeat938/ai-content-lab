#!/usr/bin/env python3
"""gm may propose; gm may never judge.

K, 2027-01-02: gm helps plan, fix and develop every job. The trap is obvious: an LLM verdict cannot
FAIL, so if a publish path ever waited for gm's opinion the upload bar would become a rubber stamp.
This test therefore proves four things:

  1. the facts pack is measured, not empty (gm without facts invents them);
  2. a missing key or an empty pack is BLIND (exit 2), never a quiet pass;
  3. the request keeps the settings the free tier needs (a model that answers, thinkingBudget 0 --
     without it the model spends the budget thinking and returns 300 characters);
  4. no publish path imports gm.

A live call runs only with GM_LIVE=1, because the free tier is a daily quota.
"""
import importlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gm  # noqa: E402

PUBLISH_PATHS = ("publish_shorts.py", "publish_youtube.py", "upload_gate.py", "publish_batch.py",
                 "publish_motion.py", "standard_clip.py")


def main() -> int:
    fails = 0

    def check(label, cond, detail=""):
        nonlocal fails
        print(("ok   " if cond else "FAIL ") + label + (f" -- {detail}" if detail and not cond else ""))
        fails += 0 if cond else 1

    f = gm.facts()
    check("the facts pack carries a measured watch-hours line", "long-form h" in f, f[:120])
    check("the facts pack carries the active channels",
          all(c in f for c in json.load(open(os.path.join(REPO, "content", "CHANNELS_ACTIVE.json"),
                                             encoding="utf-8"))["active"]), f[:200])

    saved_key, saved_facts = os.environ.get("GEMINI_API_KEY"), gm.facts
    try:
        os.environ["GEMINI_API_KEY"] = ""
        try:
            gm.ask("x", "facts")
            check("a missing key is BLIND", False, "ask() returned instead of exiting")
        except SystemExit as e:
            check("a missing key is BLIND", "BLIND" in str(e), str(e))
        os.environ["GEMINI_API_KEY"] = "dummy"
        try:
            gm.ask("x", "   ")
            check("an empty facts pack is BLIND", False, "ask() returned")
        except SystemExit as e:
            check("an empty facts pack is BLIND", "BLIND" in str(e), str(e))
    finally:
        if saved_key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = saved_key

    sent = {}

    class FakeResp:
        def read(self, *a):
            return json.dumps({"candidates": [{"content": {"parts": [{"text": "คำตอบ"}]}}]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    real = gm.urllib.request.urlopen

    def fake(req, *a, **k):
        sent["url"] = req.full_url
        sent["body"] = json.loads(req.data.decode())
        return FakeResp()

    gm.urllib.request.urlopen = fake
    try:
        text, model = gm.ask("คำถาม", "facts ที่วัดแล้ว")
    finally:
        gm.urllib.request.urlopen = real
    check("the request asks for thinkingBudget 0",
          sent["body"]["generationConfig"].get("thinkingConfig", {}).get("thinkingBudget") == 0,
          json.dumps(sent["body"]["generationConfig"])[:120])
    check("the measured facts travel with the question",
          "facts ที่วัดแล้ว" in sent["body"]["contents"][0]["parts"][0]["text"])
    check("the answer comes back whole", text == "คำตอบ" and model == gm.MODEL, f"{model}/{text}")

    # Every job leaves a record that can be checked (K: "ทุกงาน เล็กหรือใหญ่").
    import tempfile
    td = tempfile.mkdtemp(prefix="gm_tasks_")
    gm.TASKS = td
    tpath = gm.write_task("ทดสอบงานเล็ก", "plan จาก gm", gm.MODEL)
    problems = gm.task_problems(tpath)
    check("a fresh task record is refused until the decision and the result are written",
          "no result line" in problems or "the result carries no measured number" in problems,
          str(problems))
    body = open(tpath, encoding="utf-8").read().replace("- result:", "- result: 0.043 similarity", 1)
    open(tpath, "w", encoding="utf-8").write(body)
    check("a task record with a measured result passes", not gm.task_problems(tpath),
          str(gm.task_problems(tpath)))

    # The free tier is a daily quota; past the cap gm must refuse instead of burning 429s.
    saved_notes = gm.NOTES
    gm.NOTES = td
    os.makedirs(td, exist_ok=True)
    with open(os.path.join(td, gm.time.strftime("%Y-%m-%d") + ".jsonl"), "w", encoding="utf-8") as f:
        f.write("{}\n" * gm.DAILY_CAP)
    check("past the daily cap gm refuses with BLIND", gm.main(["ask", "x"]) == 2, "main returned")
    gm.NOTES = saved_notes

    offenders = [p for p in PUBLISH_PATHS
                 if re.search(r"^\s*(import gm|from gm import|import gm\b)",
                              open(os.path.join(HERE, p), encoding="utf-8").read(), re.M)]
    check("no publish path imports gm", not offenders, str(offenders))

    if os.environ.get("GM_LIVE") == "1":
        live, model = gm.ask("ตอบหนึ่งบรรทัด: ควรวัดอะไรก่อนเพื่อพิสูจน์ว่า retention ดีขึ้น?", gm.facts(), 400)
        check("a live call answers", bool(live.strip()), f"{model}: {live[:80]!r}")
    else:
        print("skip a live call (set GM_LIVE=1 to spend the free quota)")

    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
