#!/usr/bin/env python3
"""Ask every narrator which one actually answers, and print the evidence.

Measured 2026-12-21: the 08:58 night build shipped all nine pieces on `voice: gtts`
-- the robotic Google Translate voice -- because edge-tts is refused from GitHub
runner IPs, OpenVoice has no checkpoint on the runner, and Fish had no key. The
retention curve says a view lasts 25-39 s, so the voice is the product.

This probe synthesises one Thai sentence per provider and reports the duration and
the bytes produced. It exits 0 only when at least one *neural* provider answered
(edge, ktone, fish, gemini); gtts alone is not good enough to ship.

    python3 scripts/tts_probe.py            # all providers
    python3 scripts/tts_probe.py --json out.json
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

VOICE = "th-TH-NiwatNeural"
SENTENCE = "คืนนี้ ถ้าคุณนอนไม่หลับ ไม่ต้องฝืนหลับ ลองวางมือไว้บนท้อง"


def used_from(stderr_text: str) -> str:
    """The provider that really spoke, read off synth_auto's own stderr line."""
    used = [ln.split("voice:", 1)[1].split()[0]
            for ln in stderr_text.splitlines() if "voice:" in ln]
    return used[-1] if used else ""


def seconds(path: str) -> float:
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", path],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    try:
        return float(p.stdout.strip())
    except ValueError:
        return 0.0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args(argv)

    results = {}
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "probe.mp3")

        import make_audio
        for want in ("edge", "openvoice", "fish", "gemini", "gtts"):
            row = {"ok": False, "seconds": 0.0, "used": "", "error": ""}
            err = io.StringIO()
            try:
                with contextlib.redirect_stderr(err):
                    got = make_audio.synth_auto(SENTENCE, VOICE, "+0%", "+0Hz",
                                                out, narrator=want)
                row["used"] = used_from(err.getvalue())
                # A named-but-unready narrator silently falls back to edge, so the
                # verdict is "the provider I asked for answered", not "some audio came out".
                row["ok"] = bool(got) and row["used"] == want
                row["seconds"] = round(seconds(out), 2) if got else 0.0
                if not got:
                    row["error"] = "provider returned nothing"
            except Exception as e:  # noqa: BLE001 -- a probe reports, it does not raise
                row["error"] = f"{type(e).__name__}: {str(e)[:120]}"
            results[want] = row
            print(f"{want:10} {'OK ' if row['ok'] else 'no '} {row['seconds']:6.2f}s  "
                  f"used={row['used'] or '-'}  {row['error']}")

    neural = [k for k in ("edge", "openvoice", "fish", "gemini") if results[k]["ok"]]
    print(f"\nneural providers that answered: {', '.join(neural) or 'NONE'}")
    if a.json:
        json.dump({"results": results, "neural": neural}, open(a.json, "w"), indent=2)
    return 0 if neural else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
