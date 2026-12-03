#!/usr/bin/env python3
"""Watch and listen to a video the way a viewer does.

Every gate we had until now read metadata: duration, resolution, bitrate, an md5. None of
them can tell whether the opening earns the next ten seconds, whether the pictures match
what the voice says, or whether the file is 90 minutes of one narrator reading at a pace
nobody can follow. This adds the two senses that were missing.

    python3 scripts/perceive.py --url https://youtu.be/E1gxiblSUo0
    python3 scripts/perceive.py --url ... --json /tmp/eye.json

Measured 2026-12-03: Gemini reads a public YouTube URL directly (no download, no
transcode) and returns the spoken opening in Thai and a description of the first frame.

The report is a *review*, not a gate: a language model is not deterministic, so its
score is advisory and the reasons are what a human reads. The hard refusals here are the
ones that cannot be argued with -- wrong language, no speech at all, pictures unrelated
to the narration -- and even those are printed, not enforced, until a run has shown the
judgement is stable.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

MODEL = os.environ.get("PERCEIVE_MODEL", "gemini-3.5-flash-lite")
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

PROMPT = """You are reviewing a Thai YouTube video as a viewer, not as an engineer.
Watch and listen, then answer only from what you actually saw and heard.

Return JSON with exactly these keys:
{
 "language_spoken": "th|other",
 "opening_line": "the first sentence actually spoken, verbatim",
 "on_screen_first_10s": "what a viewer sees in the first ten seconds",
 "visual_matches_narration": "yes|partly|no",
 "visual_note": "one sentence on whether the pictures support the words",
 "voices": "one narrator|several",
 "pacing": "slow|steady|fast",
 "dead_air": "none|short gaps|long stretches with no speech",
 "title_promise_kept": "yes|partly|no",
 "title_note": "does the video deliver what the title promises, and when does it start to",
 "first_weakness": "the single most likely reason a viewer leaves before 2 minutes",
 "score_0_10": 0,
 "reasons": ["short factual observations, max 4"]
}

Score 0-10 for 'a stranger stays past two minutes'. Be harsh: most videos are 4-6.
"""


def ask(url: str, model: str) -> dict:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("BLIND: no GEMINI_API_KEY -- cannot see or hear anything")
    body = {"contents": [{"parts": [{"file_data": {"file_uri": url}}, {"text": PROMPT}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
    req = urllib.request.Request(
        ENDPOINT.format(model=model), data=json.dumps(body).encode(),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=300))
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"model refused the video: {exc.code} {exc.read().decode()[:300]}")
    parts = d["candidates"][0]["content"].get("parts") or []
    text = "".join(p.get("text", "") for p in parts)
    return json.loads(text)


def verdict(r: dict) -> tuple[str, list[str]]:
    """What cannot be argued with, separated from what a model merely opined."""
    hard = []
    if r.get("language_spoken") != "th":
        hard.append("the audio is not Thai")
    if r.get("dead_air") == "long stretches with no speech":
        hard.append("long stretches with no speech")
    if r.get("visual_matches_narration") == "no":
        hard.append("the pictures do not support the words")
    if r.get("voices") == "several":
        hard.append("more than one narrator")
    if hard:
        return "REFUSED", hard
    if (r.get("score_0_10") or 0) < 5 or r.get("title_promise_kept") == "no":
        return "FLAGGED", [r.get("first_weakness", "weak opening")]
    return "OK", []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--json", metavar="PATH")
    ap.add_argument("--model", default=MODEL)
    a = ap.parse_args()
    r = ask(a.url, a.model)
    state, why = verdict(r)
    print(f"\n{state}  {a.url}")
    print(f"  opening : {r.get('opening_line','')[:90]}")
    print(f"  screen  : {str(r.get('on_screen_first_10s',''))[:90]}")
    print(f"  voice   : {r.get('voices')} / {r.get('pacing')} / dead air: {r.get('dead_air')}")
    print(f"  promise : {r.get('title_promise_kept')} -- {str(r.get('title_note',''))[:70]}")
    print(f"  pictures: {r.get('visual_matches_narration')} -- {str(r.get('visual_note',''))[:70]}")
    print(f"  weakness: {str(r.get('first_weakness',''))[:90]}")
    print(f"  score   : {r.get('score_0_10')}/10")
    for reason in r.get("reasons") or []:
        print(f"    - {reason}")
    if why:
        print(f"  verdict : {state} because {', '.join(why)}")
    if a.json:
        json.dump({"url": a.url, "model": a.model, "state": state, "why": why, "report": r},
                  open(a.json, "w"), ensure_ascii=False, indent=2)
    return 1 if state == "REFUSED" else 0


if __name__ == "__main__":
    sys.exit(main())
