#!/usr/bin/env python3
"""Refuse a narration script that repeats what the channel already published.

Measured 2026-12-28: dharma's distribution collapsed 12-05 -> 12-14 (6,137 -> 329 views/day)
while the channel was publishing near-duplicate TTS compilations, and YouTube showed roughly
1,000 impressions per upload then stopped. `upload_gate.py` already refuses a duplicate of an
*uploaded file* (md5, bed id, n-gram 45%); this guard looks one step earlier, at the *text*, so a
repeat is refused before a four-hour render rather than after it.

The measure is the Jaccard overlap of character 6-grams: Thai has no word spaces, and a clause
that is reused verbatim has to show up as shared character runs. The threshold is not a guess --
see `docs/SCRIPT-DUP-GUARD-2026-12-28.md` for the distribution it was set from.

    python3 scripts/script_dup_guard.py --corpus content --candidate content/night_x/01_a.txt
    exit 0 pass, 1 refuse (too similar), 2 BLIND (corpus too small to judge)
"""
import argparse
import json
import os
import re
import sys

GRAM = 6
DEFAULT_LIMIT = 0.35      # set from the measured distribution, see the doc
MIN_CORPUS = 5            # fewer scripts than this cannot support a verdict -> BLIND, not zero


def normalise(text: str) -> str:
    return re.sub(r"[\s\.\,\!\?\"\'\(\)\[\]—–\-]+", "", text)


def grams(text: str, n: int = GRAM) -> set:
    s = normalise(text)
    return {s[i:i + n] for i in range(len(s) - n + 1)} if len(s) >= n else set()


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def read_script(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def corpus_texts(root: str, exclude: str = "") -> dict:
    """Every narration `.txt` under root, skipping the candidate's own file."""
    out = {}
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if not name.endswith(".txt"):
                continue
            p = os.path.join(dirpath, name)
            if exclude and os.path.abspath(p) == os.path.abspath(exclude):
                continue
            out[p] = read_script(p)
    return out


def check(candidate_text: str, corpus: dict, limit: float = DEFAULT_LIMIT) -> dict:
    if len(corpus) < MIN_CORPUS:
        return {"verdict": "blind", "reason": f"{len(corpus)} script(s) in the corpus, need "
                                             f"{MIN_CORPUS}: a duplicate cannot be judged against "
                                             f"almost nothing", "worst": None}
    cg = grams(candidate_text)
    if not cg:
        return {"verdict": "blind", "reason": "the candidate is too short to compare", "worst": None}
    scored = sorted(((jaccard(cg, grams(t)), p) for p, t in corpus.items()), reverse=True)
    worst_score, worst_path = scored[0]
    verdict = "refuse" if worst_score >= limit else "pass"
    return {"verdict": verdict, "worst": {"similarity": round(worst_score, 4), "script": worst_path},
            "limit": limit, "grams": len(cg),
            "reason": (f"{worst_score:.0%} of its 6-grams already appear in {worst_path}: the "
                       f"channel has published this text before (limit {limit:.0%})")
            if verdict == "refuse" else ""}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True, help="script file, or a directory of pieces")
    ap.add_argument("--corpus", default="content", help="tree of already-published scripts")
    ap.add_argument("--limit", type=float, default=DEFAULT_LIMIT)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    files = ([a.candidate] if os.path.isfile(a.candidate)
             else sorted(os.path.join(a.candidate, f) for f in os.listdir(a.candidate)
                         if f.endswith(".txt") and f[0].isdigit()))
    if not files:
        print(f"BLIND: no scripts under {a.candidate}", file=sys.stderr)
        return 2
    text = "\n".join(read_script(p) for p in files)
    corpus = corpus_texts(a.corpus, exclude=files[0] if len(files) == 1 else "")
    corpus = {p: t for p, t in corpus.items() if os.path.abspath(p) not in
              {os.path.abspath(f) for f in files}}
    res = check(text, corpus, a.limit)
    res["candidate"] = a.candidate
    res["corpus_size"] = len(corpus)
    print(json.dumps(res, ensure_ascii=False) if a.json else
          f"{res['verdict'].upper()}: {res.get('reason') or 'no published script is this close'}")
    return {"pass": 0, "refuse": 1}.get(res["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
