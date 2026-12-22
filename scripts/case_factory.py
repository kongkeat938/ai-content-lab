#!/usr/bin/env python3
"""Generate defect cases continuously and label them with a machine, not an opinion.

The proposal was: make cases 24/7 and train on them. The cases are easy; the label is
the whole problem. A case whose answer comes from the same model that wrote it teaches
nothing -- it just multiplies that model's priors, and the standard failure is collapse
toward confident nonsense. So every case here is labelled by RUNNING CODE: a mutation
is applied to a scratch copy and the guard suite says whether it was caught.

What that buys, measured rather than assumed:
* a mutation that NO guard catches is a real gap in our tests -- that is the case worth
  writing a new guard for, and it is the only kind of case that carries new information;
* re-running the whole catalogue after every commit is mutation testing: it proves the
  guards still catch what they caught before.

It does NOT train the model. There are no weights here to train, and a self-labelled
corpus would make a worse model, not a better one. It produces what a training run
would need later -- (state, mutation, verdict) rows with a machine-checkable label.

    python3 scripts/case_factory.py            # run every mutation, print the table
    python3 scripts/case_factory.py --append   # also append to docs/drill_ledger.jsonl
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "docs", "drill_ledger.jsonl")

# Cheap guards only: a case is labelled by "did any of these fail", so the suite must be
# fast enough to run per mutation and must not need ffmpeg, a GPU, or the network.
GUARDS = [
    "test_daily_engine.py", "test_rail_chain.py", "test_qa_length_band.py",
    "test_publish_slot.py", "test_publish_batch_channels.py", "test_longform_due.py",
    "test_manifest_qa.py", "test_manifest_ids.py", "test_rebuild_key.py",
    "test_angle_pool.py",
]


def _sub(repo, rel, old, new):
    p = os.path.join(repo, rel)
    if not os.path.exists(p):
        return False
    body = open(p, encoding="utf-8").read()
    if old not in body:
        return False
    open(p, "w", encoding="utf-8").write(body.replace(old, new, 1))
    return True


def _json_sub(repo, rel, fn):
    p = os.path.join(repo, rel)
    if not os.path.exists(p):
        return False
    data = json.load(open(p, encoding="utf-8"))
    if not fn(data):
        return False
    json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return True


def _rows(data):
    v = data.get("videos") or data.get("shorts")
    return list(v.values()) if isinstance(v, dict) else v


MUTATIONS = [
    ("dispatch removed from genx builder", lambda r: _sub(
        r, ".github/workflows/genx-longform.yml",
        "gh workflow run publish-batch.yml", "true")),
    ("cron line dropped from genx builder", lambda r: _sub(
        r, ".github/workflows/genx-longform.yml", '    - cron: "17 3 * * *"\n', "")),
    ("actions: write removed from publish-batch", lambda r: _sub(
        r, ".github/workflows/publish-batch.yml", "actions: write", "actions: read")),
    ("dharma dropped from publish-batch matrix", lambda r: _sub(
        r, ".github/workflows/publish-batch.yml",
        "          - channel: dharma\n            manifest: content/ch2_publish.json\n", "")),
    ("QA band removed", lambda r: _sub(
        r, "scripts/qa_gate.py", "(85 * 60, 100 * 60),", "")),
    ("cron step parsing reverted", lambda r: _sub(
        r, "scripts/longform_due.py", "def _field(", "def _field_unused(")),
    ("blank input falls back to the fixed set", lambda r: _sub(
        r, ".github/workflows/night-compilation.yml",
        'CONTENT="content/night_auto_$(date -u +%G%V)_r${GITHUB_RUN_NUMBER:-0}"',
        'CONTENT="content/night_dharma_01"')),
    ("stale video id in a manifest", lambda r: _json_sub(
        r, "content/ch1_publish.json",
        lambda d: bool(_rows(d)) and _set_first_id(_rows(d)))),
    ("duplicate manifest entry", lambda r: _json_sub(
        r, "content/ch2_publish.json", _dup)),
    ("workflow_run trigger removed from rail-due", lambda r: _sub(
        r, ".github/workflows/rail-due.yml", "  workflow_run:", "  #workflow_run:")),
]


def _set_first_id(rows):
    for v in reversed(rows):
        if isinstance(v, dict) and v.get("video_id"):
            v["video_id"] = "AAAAAAAAAAA"
            return True
    return False


def _dup(d):
    rows = _rows(d)
    if not rows:
        return False
    clone = dict(rows[-1])
    clone["key"] = str(clone.get("key")) + "_dup"
    for field in ("videos", "shorts"):
        v = d.get(field)
        if isinstance(v, dict):
            v[clone["key"]] = clone
            return True
        if isinstance(v, list):
            v.append(clone)
            return True
    return False


LIVE_GUARD = "verify_live_manifest.py"
# Token-free witness: oEmbed answers 200 for a public video and 404 for an id that is not
# on YouTube, so a manifest row that carries a dead id is caught without any credential.
# The token-gated guard above is blind on a runner without YT_*_REFRESH_TOKEN, which is how
# "stale video id in a manifest" was recorded as SURVIVED on 2026-12-22.
ID_WITNESS = "verify_video_ids.py"


def run_guards(repo):
    """Offline guards first; the live one only when a token is present, because a
    manifest can only be contradicted by the channel itself."""
    caught = []
    for g in GUARDS:
        p = os.path.join(repo, "scripts", g)
        if not os.path.exists(p):
            continue
        r = subprocess.run([sys.executable, p], cwd=repo, capture_output=True, text=True,
                            timeout=180, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            caught.append(g)
    if not caught and os.environ.get("YT_CH1_REFRESH_TOKEN") and os.environ.get("YT_CH2_REFRESH_TOKEN"):
        r = subprocess.run([sys.executable, os.path.join(repo, "scripts", LIVE_GUARD)],
                           cwd=repo, capture_output=True, text=True, timeout=300,
                           stdin=subprocess.DEVNULL)
        if r.returncode == 1:
            caught.append(LIVE_GUARD + " (live)")
    if not caught:
        p = os.path.join(repo, "scripts", ID_WITNESS)
        if os.path.exists(p):
            r = subprocess.run([sys.executable, p], cwd=repo, capture_output=True, text=True,
                               timeout=600, stdin=subprocess.DEVNULL)
            if r.returncode == 1:
                caught.append(ID_WITNESS + " (oembed)")
    return caught


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--append", action="store_true")
    a = ap.parse_args()
    rows, gaps = [], []
    for name, fn in MUTATIONS:
        tmp = tempfile.mkdtemp(prefix="case-")
        repo = os.path.join(tmp, "repo")
        shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.mp4", "*.wav"))
        try:
            applied = fn(repo)
            caught = run_guards(repo) if applied else []
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        verdict = "not-applicable" if not applied else ("caught" if caught else "SURVIVED")
        rows.append({"mutation": name, "verdict": verdict, "caught_by": caught,
                     "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
        if verdict == "SURVIVED":
            gaps.append(name)
        print(f"{verdict:14} {name:45} {','.join(g.replace('test_','').replace('.py','') for g in caught) or '-'}")
    print(f"\n{sum(r['verdict']=='caught' for r in rows)}/{len(rows)} mutations caught, "
          f"{len(gaps)} survived")
    if a.append:
        os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
        with open(LEDGER, "a", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print("appended to docs/drill_ledger.jsonl")
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(main())
