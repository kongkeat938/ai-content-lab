#!/usr/bin/env python3
"""Guard the measured lever: the opening must be concrete, not abstract.

Measured 2026-11-09: dharma's 120-min long-form keeps only 28.9% of viewers at
the 2:00 mark (71% leave), while the channel's winning Shorts are all *specific
and actionable* ("นอนไม่หลับ? ลองทำท่านี้ 10 วินาที", "วางมือบนท้องนะ"). The old
long-form hook was abstract ("ไม่ต้องทำอะไรเลย") and matched nothing that works.

The decision (docs/DECISION-2026-11-09.md) therefore rewrote the dharma hook and
the night-set opening angle to open with a concrete action a listener can do at
once. This test fails if either drifts back to pure abstraction, so the fix cannot
be silently lost in a later edit.

    python3 scripts/test_hook_concrete.py
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# A concrete action cue a listener can act on immediately. The proven winners
# use this shape; an abstract reassurance does not. Per channel: genx is
# philosophy (a calming action), knowledge is general knowledge (a curiosity cue
# the listener already feels: "รู้ไหม", "คำถามคาใจ").
CHANNEL_CUES = {
    "dharma.md": ("วางมือ", "หายใจเข้า", "หายใจออก", "ลองทำ", "ลองกด", "ปล่อยลมหายใจ"),
    "genx.md": ("วางมือ", "หายใจเข้า", "หายใจออก", "ลองทำ", "ปล่อยลมหายใจ"),
    "knowledge.md": ("รู้ไหม", "คำถามคาใจ", "เคยสงสัย"),
}

# The knowledge channel's long-form must open a curiosity, not a flat fact.
# Measured 2026-11-16: the pivot replaced the family warm-scene hook (mid-retention
# 13.7%, which killed the feed) with a question, so the guard enforces the question
# shape, not just a warm image.
_KNOWLEDGE_CURIOSITY = re.compile(
    r"ทำไม|รู้ไหม|รู้หรือไม่|เพราะอะไร|ความจริง|ที่แท้จริง|ความลับ|คำถาม|เคยสงสัย|"
    r"มหัศจรรย์|เหลือเชื่อ|ไม่น่าเชื่อ")
TENSION_HOOKS = {"knowledge.md": _KNOWLEDGE_CURIOSITY}

# The panel's other half of the lever: the promise must land fast. edge-tts Thai
# speaks ~9 characters per second here, so 220 characters is ~24 s -- inside the
# 30 s ceiling qa_gate enforces. Measured 2026-11-09: a 361-char hook spoke for
# 40.3 s, which both failed qa_gate (state=blocked) and matched the 28.9% retention
# at 2:00 -- a long opening is where the 71% who leave are lost.
MAX_HOOK_CHARS = 220


def fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    sys.exit(1)


def main() -> int:
    # Every channel's hook, not just dharma: measured 2026-11-09, genx was 279
    # chars (~31 s) -- over qa_gate's 30 s ceiling, so the next genx long-form
    # would have been vetoed before anyone noticed.
    for fname, cues in CHANNEL_CUES.items():
        hook_path = os.path.join(ROOT, "content", "hooks", fname)
        if not os.path.exists(hook_path):
            fail(f"missing {hook_path}")
        hook = open(hook_path, encoding="utf-8").read()
        if not any(c in hook for c in cues):
            fail(f"{fname} has no concrete cue (one of {cues}); the measured "
                 "lever is a concrete opening")
        need = TENSION_HOOKS.get(fname)
        if need and not need.search(hook):
            fail(f"{fname} has no tension marker; its long-form died on a flat "
                 "warm-scene hook (13.7% mid-retention), so the opening must carry "
                 "a question, a hidden truth or a loss")
        chars = len(hook.strip())
        if chars > MAX_HOOK_CHARS:
            fail(f"{fname} is {chars} chars (~{chars/9:.0f}s spoken); it must be "
                 f"<= {MAX_HOOK_CHARS} so the promise lands before the 30 s "
                 "ceiling. A long opening is where retention is lost and qa_gate "
                 "blocks it.")

    gen = open(os.path.join(HERE, "gen_night_scripts.py"), encoding="utf-8").read()
    m = re.search(r'\(\s*"open"\s*,\s*"([^"]+)"', gen)
    if not m:
        fail("could not find the 'open' angle in gen_night_scripts.py ARC")
    open_angle = m.group(1)
    # K (2026-12-29): the opening is a story or tonight's specific suffering. A physical
    # instruction there is the banned shape (the viewer is already lying down).
    if not any(c in open_angle for c in ("เรื่องเล่า", "ทุกข์เฉพาะจุด", "นิทาน", "กฎแห่งกรรม")):
        fail("the night-set opening angle lost its story/suffering anchor; it must open "
             f"with a tale, not an abstraction. Got: {open_angle!r}")
    for banned in ("วางมือ", "สูดลมหายใจ", "กำมือ", "คลายมือ", "micro-action"):
        if banned in open_angle:
            fail(f"the night-set opening angle asks for '{banned}'; K moved relaxation to "
                 "the tail of the clip (2026-12-29)")

    # Retention lever #2 (measured 2026-11-18): the 120-min curve holds 97.9% at
    # 1:12 then drops to 28.4% by 2:24 -- 71% leave inside the first piece, where
    # the concrete opening hands over to abstract narration. The panel's fix is a
    # doable micro-action running through the whole first piece and a bridge into
    # the next, never a "we are done, you may leave" beat. Guard both halves so the
    # fix cannot drift back to a self-closing piece.
    dharma_hook = open(os.path.join(ROOT, "content", "hooks", "dharma.md"),
                       encoding="utf-8").read().strip()
    last = dharma_hook.splitlines()[-1]
    bridge_cues = ("ไปต่อ", "ด้วยกัน", "ค่อย ๆ", "ค่อยๆ", "แล้วต่อ", "แล้วค่อย")
    if not any(c in last for c in bridge_cues):
        fail(f"the dharma hook must end with a bridge into the piece, not a close "
             f"(a closing line is where the 71% leave). Last line: {last!r}")
    # And the generator's prompt must carry the anti-drop rules for the open piece.
    for needle, why in (
        ("กติกากันคนออกกลางทาง", "the anti-drop rule block"),
        ("ประโยคสะพาน", "the bridge instruction for the opening piece"),
        ("อย่าจบแบบปิดประเด็น", "the no-self-close rule for later pieces"),
    ):
        if needle not in gen:
            fail(f"gen_night_scripts.py lost {why} ({needle!r}); the retention fix "
                 "has drifted back out of the prompt")

    print("OK: every channel hook is concrete and short (the measured retention "
          "lever), the night-set opening is a story, and the "
          "generator keeps a micro-action running with a bridge instead of a close")
    return 0


if __name__ == "__main__":
    sys.exit(main())
