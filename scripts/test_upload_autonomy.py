#!/usr/bin/env python3
"""ak publishes on its own — and nothing may quietly put an approval gate back.

K (2026-11-21): "ตอนนี้ระบบสร้างคลิปได้มาตรฐานแล้ว ยกเลิกกฏรอ K อนุมัติอัพออกเลย
อัพได้ตลอดเวลาเลย แล้วแต่ ak บริหาร". The gates still bind; the human approval step does not.

This guard sweeps the three documents that state the rule and the four scripts that
actually publish, and it proves itself by feeding a doc set that still demands K's
approval through the same checks -- a check that cannot fail proves nothing.

    python3 scripts/test_upload_autonomy.py
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DOCS = ["AGENTS.md", ".openhands/memory/MEMORY.md", "docs/PROJECT-MAP.md"]
PUBLISHERS = ["publish_shorts.py", "add_release_to_manifest.py", "publish_motion.py",
              "shorts_from_long.py"]

# An affirmative claim that a publish waits for K. The AGENTS.md line that *retires* the
# rule says "the old ... rule is gone", so only bolded / standalone claims count.
FORBIDDEN = [
    r"\*\*K alone approves",
    r"Only K approves a publish",
    r"upload only when K orders",
    r"K\s*คนเดียวอนุมัติ",
    r"ak does not upload",
    r"(?<!ยกเลิกกฏ)รอ\s*K\s*อนุมัติ",   # the quote of the *removal* is allowed
]
AUTONOMY = ["ak publishes on its own", "อัพได้ตลอดเวลา"]

# K (2026-11-29): "PC1 ไม่ต้องใช้แล้ว ... ak มีอิสระ". A doc may *record* what PC1 was;
# it may not make PC1 a route again.
PC1_REQUIRED = [
    r"ต้องมี\s*PC1",
    r"ต้องใช้\s*PC1",
    r"bring PC1 up",
    r"run (?:this |it )?on PC1\b",
    r"PC1\s*=\s*ak'?s hands",
]
PC1_RETIRED = ["PC1 is retired", "PC1 ปลดระวาง"]


def doc_problems(docs: dict[str, str]) -> list[str]:
    out = []
    for name, text in docs.items():
        for pat in FORBIDDEN:
            if re.search(pat, text):
                out.append(f"{name}: still carries the retired approval rule ({pat})")
        for pat in PC1_REQUIRED:
            if re.search(pat, text):
                out.append(f"{name}: still routes work through PC1 ({pat})")
    joined = "\n".join(docs.values())
    if not any(p in joined for p in AUTONOMY):
        out.append("no document states the autonomy rule -- it was dropped, not retired")
    if not any(p in joined for p in PC1_RETIRED):
        out.append("no document states that PC1 is retired -- the dependency can creep back")
    return out


def publisher_problems(scripts: dict[str, str]) -> list[str]:
    out = []
    for name, text in scripts.items():
        for needle in ("docs/reviews", "review_ledger", "await_approval", "approval_required"):
            if needle in text:
                out.append(f"{name}: publish path still consults an approval gate ({needle})")
    return out


def public_problems(scripts: dict[str, str]) -> list[str]:
    """A publish that defaults to private is a green receipt nobody can watch.

    Measured 2026-11-24: `publish_motion.py` defaulted to `--privacy private`, so
    Short 102 went up invisible (API privacyStatus=private, oEmbed 403, absent
    from the channel feed) while its manifest entry read as published. This can
    FAIL: put `default="private"` back on any publisher and the run exits 1.
    """
    out = []
    manifest_writers = {"publish_shorts.py", "publish_motion.py"}
    for name, text in scripts.items():
        m = re.search(r'"--privacy",\s*default="([a-z]+)"', text)
        if not m:
            continue
        if m.group(1) != "public":
            out.append(f"{name}: --privacy defaults to {m.group(1)!r}; a publish "
                       f"must be public unless the operator asks otherwise")
        if name in manifest_writers and not re.search(r'"privacy":\s*args\.privacy', text):
            out.append(f"{name}: records an upload without stating its privacy, so a "
                       f"private clip would read as published")
    return out


def cap_problems() -> list[str]:
    """Autonomy is not a flood: the Short uploader must hold on cap and gap."""
    from datetime import datetime, timedelta, timezone

    sys.path.insert(0, HERE)
    import shorts_from_long as S

    now = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)
    cid = "UCI6EfsgM1HNjrYarvigxyrQ"
    out = []
    if S.cap_block(cid, {"channels": {cid: [(now - timedelta(minutes=30)).isoformat()]}}, now) is None:
        out.append("the uploader allows a second upload 30 min after the last one")
    stamps = [(now - timedelta(hours=h)).isoformat() for h in (1, 5, 9)]
    if S.cap_block(cid, {"channels": {cid: stamps}}, now) is None:
        out.append("the uploader ignores the daily cap")
    if S.cap_block(cid, {"channels": {cid: [(now - timedelta(hours=3)).isoformat()]}}, now):
        out.append("the uploader refuses a legitimate upload 3 h after the last one")
    return out


def channel_problems() -> list[str]:
    """K (2026-11-24): "ถ้าได้คุณภาพ มาตรฐาน ตามที่ k กำหนด อัพอัตโนมัติได้เลย ทั้ง 3 ช่อง".

    Autonomy is only real if every channel K runs has a publish path. Measured
    2026-11-24: the pool was empty on all three channels (104/104, 129/129,
    75/75 live), so "ak may upload" was true on paper and impossible in practice
    until a spec was written. This checks the table that decides it: three
    channels, each with its own token, manifest and spec file.
    """
    sys.path.insert(0, HERE)
    import publish_shorts as P

    want = {"genx", "dharma", "kongkeat"}
    out = []
    missing = want - set(P.CHANNELS)
    if missing:
        out.append(f"no publish path for {sorted(missing)}; K runs three channels")
    tokens = {}
    for slug in want & set(P.CHANNELS):
        spec = P.CHANNELS[slug]
        for key in ("channel_id", "token", "manifest", "scripts", "work"):
            if not spec.get(key):
                out.append(f"{slug}: publish path has no {key}")
        tokens.setdefault(spec.get("token"), []).append(slug)
    for tok, slugs in tokens.items():
        if len(slugs) > 1:
            out.append(f"{slugs} share the token {tok}; one channel is one account")
    return out


def workflow_privacy_problems(workflows: dict[str, str]) -> list[str]:
    """A workflow that defaults its upload to a draft is the approval gate in disguise.

    Measured 2026-12-13: pcsev-af's scheduled runs defaulted to `unlisted` under a
    comment saying K reviews every clip, so the daily rail shipped drafts and K was
    back in the loop. K retired that rule on 2026-11-21 and restated it on
    2026-12-13: ak publishes on its own. This can FAIL: put 'unlisted' back as a
    workflow's PRIVACY default and the guard rejects it.
    """
    out = []
    for name, text in workflows.items():
        for m in re.finditer(r"PRIVACY:\s*\$\{\{\s*inputs\.privacy\s*\|\|\s*'([a-z]+)'", text):
            if m.group(1) != "public":
                out.append(f"{name}: PRIVACY defaults to {m.group(1)!r}; a scheduled run "
                           f"must publish public (K 2026-11-21, 2026-12-13)")
    return out


def main() -> int:
    docs = {}
    for rel in DOCS:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            docs[rel] = fh.read()
    scripts = {}
    for name in PUBLISHERS:
        with open(os.path.join(ROOT, "scripts", name), encoding="utf-8") as fh:
            scripts[name] = fh.read()
    workflows = {}
    wf_dir = os.path.join(ROOT, ".github", "workflows")
    for name in sorted(os.listdir(wf_dir)):
        if name.endswith((".yml", ".yaml")):
            with open(os.path.join(wf_dir, name), encoding="utf-8") as fh:
                workflows[name] = fh.read()

    bad = (doc_problems(docs) + publisher_problems(scripts)
           + public_problems(scripts) + cap_problems() + channel_problems()
           + workflow_privacy_problems(workflows))
    for b in bad:
        print(f"FAIL: {b}")
    if bad:
        return 1

    # The guard must be able to FAIL.
    stale = {"AGENTS.md": "**Only K approves a publish.** The ledger decides.",
             "docs/PROJECT-MAP.md": "upload only when K orders"}
    caught = doc_problems(stale)
    if len(caught) < 2:
        print(f"FAIL: the guard let a stale approval rule through ({caught})")
        return 1
    pc1 = {"AGENTS.md": "Render on PC1. PC1 is retired only in name.\n"
                        "bring PC1 up before you build a long-form master"}
    caught_pc1 = [c for c in doc_problems(pc1) if "PC1" in c]
    if not caught_pc1:
        print("FAIL: the guard let a PC1 dependency through")
        return 1
    stale_wf = {"x.yml": "      PRIVACY: ${{ inputs.privacy || 'unlisted' }}\n"}
    if not workflow_privacy_problems(stale_wf):
        print("FAIL: the guard let a workflow default its upload back to a draft")
        return 1
    print(f"OK: ak publishes on its own in {len(docs)} doc(s) and {len(scripts)} publish "
          f"path(s); the guard rejects a stale rule in {len(caught)} ways and a PC1 "
          f"dependency in {len(caught_pc1)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
