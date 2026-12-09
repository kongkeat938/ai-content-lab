"""Google Gemini for the two lanes that need outside knowledge and a voice.

Two jobs, one key:
  ask  -- answer a Thai question with Google Search grounding and hand back the sources,
          so a PCSEV lesson can carry a real citation instead of our own confidence.
  tts  -- render a script to speech with Gemini TTS. edge-tts is blocked from GitHub
          runner IPs (close 1006) and gTTS is the flat fallback; this path is neither.

The key is read from GEMINI_API_KEY (or GOOGLE_API_KEY) and is never printed, logged, or
written to disk. Without a key every command exits 3 with one line, so a caller that
forgot the secret fails closed instead of publishing an ungrounded lesson.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request
import wave

BASE = "https://generativelanguage.googleapis.com/v1beta"
TEXT_MODEL = os.environ.get("GEMINI_TEXT_MODEL", "gemini-3.5-flash")
TTS_MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
VOICE = os.environ.get("GEMINI_TTS_VOICE", "Kore")


def key() -> str:
    k = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not k:
        print("no GEMINI_API_KEY in the environment — refusing to answer ungrounded", file=sys.stderr)
        raise SystemExit(3)
    return k


def _post_raw(path: str, body: dict, timeout: int = 120) -> tuple[int, dict]:
    url = f"{BASE}/{path}?key={key()}"
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        return 200, json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8", "replace"))
        except Exception:
            return e.code, {}


def _post(path: str, body: dict, timeout: int = 120) -> dict:
    code, d = _post_raw(path, body, timeout)
    if code != 200:
        print(f"HTTP {code}: {json.dumps(d, ensure_ascii=False)[:300]}", file=sys.stderr)
        raise SystemExit(4)
    return d


def probe(names: list[str]) -> list[dict]:
    """Which of these models answer right now, and why not if they don't.

    A model that is listed but answers 429 (quota) or 404 (retired for this key) is not
    usable by the rail; picking one by name alone is how a build dies mid-way.
    """
    out = []
    for n in names:
        try:
            code, d = _post_raw(f"models/{n}:generateContent",
                                {"contents": [{"parts": [{"text": "ping"}]}],
                                 "generationConfig": {"maxOutputTokens": 8}}, timeout=40)
        except Exception as e:  # a hang is an answer too: this model is not usable
            out.append({"model": n, "http": 0, "ok": False, "why": type(e).__name__})
            continue
        why = ""
        if code != 200:
            why = ((d.get("error") or {}).get("message") or "")[:120]
        out.append({"model": n, "http": code, "ok": code == 200, "why": why})
    return out


def models() -> list[str]:
    """Every model this key can see, so a retired name costs one request, not a build."""
    url = f"{BASE}/models?pageSize=200&key={key()}"
    try:
        d = json.load(urllib.request.urlopen(url, timeout=60))
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}", file=sys.stderr)
        raise SystemExit(4)
    return [m["name"].split("/", 1)[-1] for m in d.get("models", [])]


def ask(question: str) -> dict:
    """Grounded answer. Returns the text and the URLs the model actually leaned on."""
    body = {
        "contents": [{"parts": [{"text": question}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.2},
    }
    d = _post(f"models/{TEXT_MODEL}:generateContent", body)
    cand = (d.get("candidates") or [{}])[0]
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts).strip()
    sources = []
    for chunk in ((cand.get("groundingMetadata") or {}).get("groundingChunks") or []):
        uri = (chunk.get("web") or {}).get("uri")
        title = (chunk.get("web") or {}).get("title")
        if uri and uri not in [s["uri"] for s in sources]:
            sources.append({"uri": uri, "title": title})
    return {"question": question, "answer": text, "sources": sources}


def search(query: str, page_size: int = 5) -> dict:
    """Query a Vertex AI Search app (the console page K linked) when its engine is configured.

    VERTEX_SEARCH_ENGINE must be the full servingConfig path, e.g.
    projects/<p>/locations/<l>/collections/default_collection/engines/<e>/servingConfigs/default_search
    A private engine needs a key that belongs to that project; a key from another project answers 403.
    """
    engine = os.environ.get("VERTEX_SEARCH_ENGINE", "").strip()
    if not engine:
        print("VERTEX_SEARCH_ENGINE is not set — cannot query the linked app", file=sys.stderr)
        raise SystemExit(3)
    url = f"https://discoveryengine.googleapis.com/v1/{engine}:search?key={key()}"
    body = {"query": query, "pageSize": page_size,
            "contentSearchSpec": {"snippetSpec": {"returnSnippet": True}}}
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        d = json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}", file=sys.stderr)
        raise SystemExit(4)
    hits = []
    for r in d.get("results") or []:
        doc = r.get("document") or {}
        hits.append({"title": (doc.get("derivedStructData") or {}).get("title")
                     or doc.get("name"), "snippet": (doc.get("derivedStructData") or {}).get("snippets")})
    return {"query": query, "hits": hits}


def tts(text: str, out: str) -> dict:
    """Write 16-bit PCM WAV at the rate the model reports (24 kHz today)."""
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}},
        },
    }
    d = _post(f"models/{TTS_MODEL}:generateContent", body, timeout=300)
    parts = (((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
    blob = next((p["inlineData"] for p in parts if "inlineData" in p), None)
    if not blob:
        print("the model returned no audio", file=sys.stderr)
        raise SystemExit(5)
    pcm = base64.b64decode(blob["data"])
    mime = blob.get("mimeType", "")
    rate = 24000
    for piece in mime.split(";"):
        if piece.strip().startswith("rate="):
            rate = int(piece.strip().split("=")[1])
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return {"out": out, "bytes": len(pcm), "rate": rate, "seconds": round(len(pcm) / 2 / rate, 2)}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        return 2
    cmd = argv[1]
    if cmd == "ask":
        q = argv[2] if len(argv) > 2 else sys.stdin.read()
        r = ask(q)
        print(r["answer"])
        for s in r["sources"]:
            print(f"source: {s['title']} {s['uri']}")
        return 0
    if cmd == "probe":
        for r in probe(argv[2:]):
            print(f"{r['http']} {r['model']} {r['why']}".rstrip())
        return 0
    if cmd == "models":
        for name in models():
            print(name)
        return 0
    if cmd == "search":
        q = argv[2] if len(argv) > 2 else sys.stdin.read()
        print(json.dumps(search(q), ensure_ascii=False, indent=1))
        return 0
    if cmd == "tts":
        if len(argv) < 4:
            print("usage: af_gemini.py tts <script.txt> <out.wav>", file=sys.stderr)
            return 2
        text = open(argv[2], encoding="utf-8").read().strip()
        print(json.dumps(tts(text, argv[3]), ensure_ascii=False))
        return 0
    print(f"unknown command {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
