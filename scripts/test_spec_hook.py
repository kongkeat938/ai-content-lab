#!/usr/bin/env python3
"""A hook must not open with a channel greeting.

Measured 2026-12-29 against the channel's own retention rows (`docs/retention_latest.json`):
every long-form episode that opened with "สวัสดีครับชาวช่องพีซีเซฟทุกคน" (the 12-question
compilations) held a median 3-27 s of its viewers, while the murals series -- which opens on the
viewer's own experience ("ถ้าคุณเคยยืนดูจิตรกรรมรามเกียรติ์...แล้วรู้สึกว่าภาพแน่นไปหมด") -- held
174-233 s. A greeting spends the only two seconds that decide whether anyone stays.

The gate is deliberately narrow: it refuses a greeting, and it warns (does not fail) on a hook over
340 characters. It does not demand a template, because the winning hook's shape is inferred from
three published episodes, not proven.
"""
import glob
import json
import os
import sys

GREETINGS = ("สวัสดี", "ยินดีต้อนรับ", "ครับทุกคน", "hello")
HOOK_WARN_CHARS = 340


def verdict(spec: dict) -> tuple[list[str], list[str]]:
    """(failures, warnings) for one spec."""
    fails, warns = [], []
    secs = spec.get("sections") or []
    if not secs:
        return ["spec has no sections"], []
    hook = (secs[0].get("text") or "").strip()
    low = hook.lower()
    for g in GREETINGS:
        if low.startswith(g) or ("ชาวช่อง" in low[:40]):
            fails.append(f"section 1 opens with a greeting ({g!r}); start on the viewer's own "
                         f"experience instead")
            break
    if len(hook) > HOOK_WARN_CHARS:
        warns.append(f"section 1 is {len(hook)} chars (>{HOOK_WARN_CHARS}); qa_gate holds the hook "
                     f"to 2-30 s, so a long first section is where a good episode dies")
    return fails, warns


def main() -> int:
    root = os.environ.get("SPEC_GLOB") or "content/af_longform/*/spec.json"
    paths = sorted(glob.glob(root))
    if not paths:
        print(f"2: no specs matched {root}", file=sys.stderr)
        return 2
    bad = 0
    for p in paths:
        name = os.path.basename(os.path.dirname(p))
        fails, warns = verdict(json.load(open(p, encoding="utf-8")))
        if fails:
            bad += 1
            print(f"FAIL {name}: {fails[0]}")
        for w in warns:
            print(f"warn {name}: {w}")
    print(f"{len(paths)} spec(s) checked, {bad} refused")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
