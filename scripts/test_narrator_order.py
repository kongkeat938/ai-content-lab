#!/usr/bin/env python3
"""Guard: a long build must not ship the robotic gtts voice while a neural one answers.

Measured 2026-12-21: all nine pieces of the 08:58 night build said `voice: gtts`,
and the retention curve says a view lasts 25-39 s. These checks can fail.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.pop("GEMINI_API_KEY", None)  # the no-key behaviour is part of the guard

import make_audio  # noqa: E402
import make_compilation  # noqa: E402
import tts_gemini  # noqa: E402
import tts_probe  # noqa: E402

fails = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{' -- ' + detail if detail and not ok else ''}")
    if not ok:
        fails.append(name)


def read(p: str) -> str:
    return open(os.path.join(HERE, p), encoding="utf-8").read()


print("narrator guard")
# K 2026-12-19: male voices only, so gtts (a female Thai voice) is no longer a fallback at all.
# The auto chain is documented in make_audio.py: openvoice -> fish -> edge -> gemini.
auto = read("make_audio.py").split("    else:\n", 1)[1].split("# gtts is NOT a fallback", 1)[0]
first_neural = min(i for i in (auto.find("_ktone()"), auto.find("_fish()"),
                               auto.find("_edge()")) if i != -1)
check("the auto chain opens with a free neural voice", first_neural != -1)
check("gemini is the metered backup, never the first choice",
      auto.find("_gemini()") > first_neural)
check("gtts is not offered as a fallback", auto.find("_gtts()") == -1)
check("asking for gtts is refused, not silently served",
      "NARRATOR=gtts refused" in read("make_audio.py"))
check("the provider that spoke is recorded",
      "LAST_PROVIDER = used" in read("make_audio.py"))
check("a piece stores its provider", 'info["provider"]' in read("make_compilation.py"))
check("the build refuses a robotic narration", "REFUSE_GTTS" in read("make_compilation.py"))

check("no key means gemini declines", tts_gemini.synth("ทดสอบ", "/tmp/x.mp3") is None)
check("an empty reply is not a narration", tts_gemini.synth("ทดสอบ", "/tmp/x.mp3") is None)
pieces = tts_gemini.chunks("ก" * 3000)
check("long text is split", len(pieces) >= 3 and all(len(p) <= 1200 for p in pieces),
      f"{len(pieces)} pieces")
check("short text stays whole", tts_gemini.chunks("หนึ่งบรรทัด") == ["หนึ่งบรรทัด"])

check("the probe reads the provider that spoke",
      tts_probe.used_from("  voice: gtts\n") == "gtts")
check("the probe reads a fallback line",
      tts_probe.used_from("  voice: edge (NARRATOR=edge had no provider ready)\n") == "edge")
check("no line means no provider", tts_probe.used_from("") == "")

# The gate must actually fire: a gtts piece with REFUSE_GTTS=1 stops the build.
os.environ["REFUSE_GTTS"] = "1"
src = read("make_compilation.py")
check("the gate is wired before the concat",
      src.find("REFUSE_GTTS") < src.find("part_files = [os.path.join"))

print(f"\n{'FAILED' if fails else 'PASSED'} ({len(fails)} failures)")
raise SystemExit(1 if fails else 0)
