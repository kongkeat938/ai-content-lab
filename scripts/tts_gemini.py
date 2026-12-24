#!/usr/bin/env python3
"""Neural Thai narration from Gemini TTS -- a key the project already holds.

Why this exists: measured 2026-12-21, the 08:58 night build shipped all nine
pieces on `voice: gtts`. edge-tts is refused from GitHub runner IPs, OpenVoice has
no checkpoint on a runner, Fish had no key -- so the robotic Google Translate
voice narrated every long video, and a view lasts 25-39 s.

Gemini TTS answers from the same API host the image rail already uses, so it is
not blocked from Actions. It returns raw 24 kHz PCM; ffmpeg wraps it as mp3 so
the rest of the pipeline does not change.

    python3 scripts/tts_gemini.py "ข้อความ" out.mp3
    GEMINI_TTS_VOICE=Kore python3 scripts/tts_gemini.py ...

Env: GEMINI_API_KEY (required), GEMINI_TTS_VOICE (default Kore),
     GEMINI_TTS_MODEL (default gemini-2.5-flash-preview-tts).
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
# K (2026-12-19): male voices only. Kore/Aoede/Leda/Zephyr are female -- a build
# that asked for one is refused rather than shipped.
MALE_VOICES = {"Puck", "Charon", "Fenrir", "Orus", "Enceladus", "Iapetus",
               "Umbriel", "Algieba", "Sadaltager", "Achird", "Zubenelgenubi"}
DEFAULT_VOICE = os.environ.get("GEMINI_TTS_VOICE", "Fenrir")
URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
       "{model}:generateContent?key={key}")
CHUNK = 1200
RATE = 24000


def male_voice(voice: str = "") -> bool:
    """True when `voice` (or the default) is on the male list."""
    return (voice or DEFAULT_VOICE) in MALE_VOICES


def available() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def chunks(text: str, limit: int = CHUNK) -> list:
    """Pack whitespace-separated runs into <=limit pieces; hard-cut a longer run.

    Thai prose carries few spaces, so a "line" can be longer than one request
    should hold -- measured by the guard: 3,000 characters arrived as one piece.
    """
    out, buf = [], ""
    for word in (text or "").split():
        while len(word) > limit:
            out.append(word[:limit])
            word = word[limit:]
        if len(buf) + len(word) + 1 > limit and buf:
            out.append(buf)
            buf = word
        else:
            buf = f"{buf} {word}".strip()
    if buf:
        out.append(buf)
    return out


def _say(text: str, voice: str) -> bytes:
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    req = urllib.request.Request(
        URL.format(model=MODEL, key=os.environ["GEMINI_API_KEY"]),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        reply = json.load(r)
    part = reply["candidates"][0]["content"]["parts"][0]["inlineData"]
    return base64.b64decode(part["data"])


def synth(text: str, out: str, voice: str = "") -> str | None:
    """Synthesise `text` to `out` (mp3). Returns `out`, or None when it cannot."""
    text = (text or "").strip()
    if not text or not available():
        return None
    voice = voice or DEFAULT_VOICE
    if not male_voice(voice):
        print(f"  gemini tts refused: {voice!r} is not on the male list "
              f"(K, 2026-12-19: male voices only)", file=sys.stderr)
        return None
    pcm = b""
    for chunk in chunks(text):
        try:
            pcm += _say(chunk, voice)
        except (urllib.error.URLError, KeyError, IndexError, ValueError) as e:
            print(f"  gemini tts failed: {type(e).__name__}: {str(e)[:120]}", file=sys.stderr)
            return None
    if len(pcm) < RATE:  # under half a second of audio is not a narration
        return None
    with tempfile.NamedTemporaryFile(suffix=".pcm", delete=False) as f:
        f.write(pcm)
        raw = f.name
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le",
                        "-ar", str(RATE), "-ac", "1", "-i", raw, out], check=True,
                       stdin=subprocess.DEVNULL)
    finally:
        os.unlink(raw)
    return out


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    print(synth(sys.argv[1], sys.argv[2]) or "nothing produced")
