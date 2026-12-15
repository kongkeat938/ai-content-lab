"""Render a spec's narration with edge-tts, for a build host that edge-tts will not serve.

The GitHub runner is refused by edge-tts, so the long-form build falls back to gTTS, whose
Thai voice is ~7 kHz wide -- telephone band, which av_audit holds. This pod is not refused
(measured 2026-12-15: edge output is 22 kHz wide), so the narration is rendered here and
committed next to the spec; `af_longform_build.py --voice-dir` picks it up.

    python3 scripts/af_render_voice.py --spec content/af_longform/ramakien_03/spec.json
"""
import argparse
import asyncio
import json
import os

import tempfile
import time

import edge_tts

VOICE = "th-TH-NiwatNeural"   # same voice make_compilation uses; Premwadee 1006s from this IP
CHUNK = 220      # a long paragraph in one request gets a 1006 close from the service


def chunks(text: str, size: int = CHUNK) -> list[str]:
    out, cur = [], ""
    for word in text.split():
        if len(cur) + len(word) + 1 > size and cur:
            out.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return out + ([cur] if cur else [])


async def speak(text: str, path: str, voice: str, tries: int = 3) -> None:
    for i in range(tries):
        try:
            await edge_tts.Communicate(text, voice).save(path)
            return
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 + 2 * i)


def render(text: str, path: str, voice: str) -> None:
    parts = []
    with tempfile.TemporaryDirectory() as td:
        for i, c in enumerate(chunks(text)):
            p = os.path.join(td, f"{i:03d}.mp3")
            asyncio.run(speak(c, p, voice))
            parts.append(p)
        with open(path, "wb") as out:
            for p in parts:
                out.write(open(p, "rb").read())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--voice", default=VOICE)
    a = ap.parse_args()
    spec = json.load(open(a.spec, encoding="utf-8"))
    out = a.out or os.path.join(os.path.dirname(a.spec), "audio")
    os.makedirs(out, exist_ok=True)
    for i, sec in enumerate(spec["sections"]):
        path = os.path.join(out, f"v{i:02d}.mp3")
        render(sec["text"], path, a.voice)
        print(f"  {os.path.basename(path)} {os.path.getsize(path) / 1024:.0f} kB")
    print(f"rendered {len(spec['sections'])} sections -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
