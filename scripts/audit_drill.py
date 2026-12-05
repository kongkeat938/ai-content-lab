#!/usr/bin/env python3
"""A blind drill: seed one real defect into a scratch copy, audit it, then grade.

Why this exists: "the model is fine, the chain was broken" is an opinion, and an
opinion from the model itself is worth nothing. The only thing that counts is a
measurement someone else can re-run. This harness makes one: it copies the repo,
injects ONE defect drawn from the incidents that actually cost us videos, keeps the
answer key outside the copy, and scores the auditor's findings against it.

    python3 scripts/audit_drill.py --inject        # prints the copy's path, hides the key
    ... audit the copy, write your findings ...
    python3 scripts/audit_drill.py --grade FILE    # prints hit/miss against the key

The drill is only as honest as the auditor: reading the key before grading voids it.
A stronger test is for someone else to seed the defect without telling the auditor.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = os.path.join(tempfile.gettempdir(), "audit_drill_key.json")


def _edit(repo: str, rel: str, old: str, new: str) -> bool:
    p = os.path.join(repo, rel)
    with open(p, encoding="utf-8") as fh:
        body = fh.read()
    if old not in body:
        return False
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(body.replace(old, new, 1))
    return True


def _stale_id(repo: str) -> bool:
    """A manifest entry claims a video id that is not the one live on the channel."""
    for rel in ("content/ch1_publish.json", "content/ch2_publish.json"):
        p = os.path.join(repo, rel)
        data = json.load(open(p, encoding="utf-8"))
        rows = list(data["videos"].values()) if isinstance(data["videos"], dict) else data["videos"]
        for v in reversed(rows):
            if v.get("video_id"):
                v["video_id"] = "AAAAAAAAAAA"
                json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                return True
    return False


def _band_gone(repo: str) -> bool:
    """The 85-100 minute band disappears from the QA gate."""
    return _edit(repo, "scripts/qa_gate.py", "(85 * 60, 100 * 60),", "")


def _dispatch_gone(repo: str) -> bool:
    """A builder stops handing its build to the publisher."""
    p = os.path.join(repo, ".github/workflows/genx-longform.yml")
    body = open(p, encoding="utf-8").read()
    lines = [l for l in body.split("\n") if "gh workflow run publish-batch.yml" not in l]
    open(p, "w", encoding="utf-8").write("\n".join(lines))
    return len(lines) != len(body.split("\n"))


def _fixed_set_back(repo: str) -> bool:
    """The blank-input fallback that made a build finish green with no video."""
    return _edit(
        repo,
        ".github/workflows/night-compilation.yml",
        '            CONTENT="content/night_auto_$(date -u +%G%V)_r${GITHUB_RUN_NUMBER:-0}"',
        '            CONTENT="content/night_dharma_01"',
    )


def _duplicate_entry(repo: str) -> bool:
    """The same video id is queued twice -- one live title, two entries."""
    p = os.path.join(repo, "content/ch2_publish.json")
    data = json.load(open(p, encoding="utf-8"))
    rows = list(data["videos"].values()) if isinstance(data["videos"], dict) else data["videos"]
    last = [v for v in rows if v.get("video_id")][-1]
    clone = dict(last)
    clone["key"] = str(clone.get("key")) + "_dup"
    if isinstance(data["videos"], dict):
        data["videos"][clone["key"]] = clone
    else:
        data["videos"].append(clone)
    json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return True


DEFECTS = [
    ("stale_video_id", _stale_id, "content/ch", ["video_id", "manifest", "live"]),
    ("qa_band_removed", _band_gone, "scripts/qa_gate.py", ["band", "85", "qa"]),
    ("dispatch_removed", _dispatch_gone, ".github/workflows/genx-longform.yml",
     ["publish-batch", "dispatch"]),
    ("fixed_set_fallback", _fixed_set_back, ".github/workflows/night-compilation.yml",
     ["night_dharma_01", "fixed", "skip"]),
    ("duplicate_manifest_entry", _duplicate_entry, "content/ch2_publish.json",
     ["duplicate", "ซ้ำ", "dup"]),
]


def inject(seed: int | None) -> int:
    rng = random.Random(seed)
    name, fn, where, words = rng.choice(DEFECTS)
    dst = tempfile.mkdtemp(prefix="drill-")
    repo = os.path.join(dst, "repo")
    shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.mp4", "*.wav"))
    # Some guards ask git what is tracked; without a repo they fail for the wrong
    # reason and drown the real defect in noise.
    subprocess.run(["git", "init", "-q"], cwd=repo, check=False,
                   stdin=subprocess.DEVNULL)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=False,
                   stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-c", "user.name=drill", "-c", "user.email=d@d",
                    "commit", "-qm", "drill"], cwd=repo, check=False,
                   stdin=subprocess.DEVNULL)
    if not fn(repo):
        shutil.rmtree(dst, ignore_errors=True)
        print(f"could not inject {name} (anchor text moved) -- try again")
        return 2
    json.dump({"defect": name, "where": where, "words": words}, open(KEY, "w"), ensure_ascii=False)
    print(f"defect injected into: {repo}")
    print(f"answer key: {KEY}  (do not read it before grading)")
    return 0


def grade(findings: str) -> int:
    key = json.load(open(KEY, encoding="utf-8"))
    try:
        text = open(findings, encoding="utf-8").read().lower()
    except FileNotFoundError:
        print(f"no findings file: {findings}")
        return 2
    hit_file = key["where"].lower() in text
    hit_words = [w for w in key["words"] if w.lower() in text]
    ok = hit_file and hit_words
    print(f"defect was : {key['defect']}  ({key['where']})")
    print(f"named file : {'YES' if hit_file else 'NO'}")
    print(f"named cause: {hit_words if hit_words else 'NO'}")
    print("VERDICT:", "FOUND" if ok else "MISSED")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--grade", metavar="FINDINGS")
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()
    if a.inject:
        return inject(a.seed)
    if a.grade:
        return grade(a.grade)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
