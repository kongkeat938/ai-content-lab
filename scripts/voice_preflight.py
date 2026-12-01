#!/usr/bin/env python3
"""Say which voice the next build will use -- and prove it, before the render.

A 20-minute 4K build spends ~8 minutes on the narration and ~200 minutes on the picture.
Finding out at minute 8 that the cloned voice is not wired is expensive, and finding out
after the upload that the channel sounds robotic is worse: make_audio's "auto" chain
silently steps down to gTTS. This runs first and prints the answer.

    python3 scripts/voice_preflight.py            # report, and probe the chosen provider
    NARRATOR=fish python3 scripts/voice_preflight.py   # fail unless the clone answers

Exit 0 = the requested voice is ready; 1 = it is not.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

PROBE_TEXT = "ทดสอบเสียงหนึ่ง สอง สาม"


def ready(module: str) -> bool:
    try:
        mod = __import__(module)
    except ImportError:
        return False
    return bool(mod.available())


def main() -> int:
    want = (os.environ.get("NARRATOR") or "auto").strip().lower()
    chain = [("openvoice", "tts_ktone"), ("fish", "tts_fish"), ("gtts", "tts_gtts")]
    have = {name: ready(mod) for name, mod in chain}

    if want in ("edge", "gtts", "fish", "openvoice"):
        provider = want
    else:
        provider = next((name for name, ok in have.items() if ok), "edge")

    probe = "skipped"
    if provider in have:
        if not have[provider]:
            print(json.dumps({"requested": want, "provider": provider, "ready": False}))
            print(f"FAIL: NARRATOR={want} needs {provider} and it is not configured",
                  file=sys.stderr)
            return 1
        mod = __import__(dict(chain)[provider])
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "probe.mp3")
            mod.synth(PROBE_TEXT, out)
            probe = f"ok {os.path.getsize(out)} bytes"

    print(json.dumps({"requested": want, "provider": provider, "ready": True,
                      "providers": have, "probe": probe}))
    if provider == "edge":
        print("WARNING: no keyless provider is set up; edge-tts is refused from runner "
              "IPs (measured 2026-12-01), so the build will likely fail at synthesis",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
