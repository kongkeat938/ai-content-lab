#!/usr/bin/env python3
"""Only male voices may narrate (K, 2026-12-19: "หยุดใช้เสียงผู้หญิง").

A female read survived in four places: make_qa_video's primary voice, make_samples,
Gemini TTS defaulting to Kore, and gtts as the last resort in make_audio's chain --
so any night where edge-tts hiccuped shipped a woman's voice with no error. This guard
fails on any of them coming back, and on the probe losing its audible change.
"""
from __future__ import annotations

import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

FEMALE_EDGE = ("PremwadeeNeural", "AcharaNeural", "PattaraNeural")
FEMALE_GEMINI = ("Kore", "Aoede", "Leda", "Zephyr", "Autonoe", "Callirrhoe",
                 "Despina", "Erinome", "Laomedeia", "Achernar", "Gacrux",
                 "Pulcherrima", "Vindemiatrix", "Sulafat")
# Production paths only: recovered/ and legacy/ are archives, and the docs quote the
# old voice on purpose.
SCAN = ("make_audio.py", "make_short.py", "make_compilation.py", "make_qa_video.py",
        "make_samples.py", "build_night.py", "tts_ktone.py", "tts_fish.py",
        "tts_gemini.py", "tts_probe.py", "af_render_voice.py", "make_night_video.py")

failures = 0


def check(ok: bool, what: str) -> None:
    global failures
    print(("ok   " if ok else "FAIL ") + what)
    failures += 0 if ok else 1


def main() -> int:
    for name in SCAN:
        path = os.path.join(HERE, name)
        if not os.path.exists(path):
            continue
        src = open(path, encoding="utf-8").read()
        code = "\n".join(line for line in src.splitlines()
                         if not line.lstrip().startswith("#"))
        for voice in FEMALE_EDGE + FEMALE_GEMINI:
            # A female id may appear only in a comment that explains the rule.
            if re.search(rf'["\']{re.escape(voice)}["\']', code):
                check(False, f"{name} still selects the female voice {voice}")
    check(True, f"{len(SCAN)} production scripts name no female voice")

    import make_audio
    src = open(os.path.join(HERE, "make_audio.py"), encoding="utf-8").read()
    check("_gtts(), \"gtts\"" not in src,
          "gtts is out of the narrator chain (its Thai voice is female)")
    check('NARRATOR=gtts refused' in src, "NARRATOR=gtts raises instead of shipping")
    check(make_audio.VOICE == "th-TH-NiwatNeural",
          f"the house voice is the male one ({make_audio.VOICE})")

    import tts_gemini
    check(tts_gemini.male_voice("Fenrir") and not tts_gemini.male_voice("Kore"),
          "Gemini accepts Fenrir and refuses Kore")
    check(tts_gemini.DEFAULT_VOICE in tts_gemini.MALE_VOICES,
          f"the Gemini default is male ({tts_gemini.DEFAULT_VOICE})")

    import make_short
    check(make_short.VOICE == "th-TH-NiwatNeural", f"shorts use the male voice ({make_short.VOICE})")
    check(make_short.RATE_ALT != make_short.RATE,
          f"the stalled-channel probe still changes something audible "
          f"({make_short.RATE} -> {make_short.RATE_ALT})")

    import make_qa_video
    check(make_qa_video.VOICE == "th-TH-NiwatNeural",
          f"QA videos use the male voice ({make_qa_video.VOICE})")

    print(("PASS" if not failures else f"FAIL -- {failures} check(s)") +
          ": male voices only")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
