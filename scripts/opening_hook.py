"""The first three lines must promise what the viewer gets tonight.

Measured 2026-12-09 on the dharma long-forms: 60-75% of viewers leave inside the
first 60 seconds, and the clips that hold best open with the outcome rather than
a slow invocation. docs/MISSION.md rule 1 is "usable takeaway that night", so the
opening is where that rule is either kept or broken.

    python3 scripts/opening_hook.py content/standard/dharma_story_02.json
"""
from __future__ import annotations

import json
import sys

LINES = 3
MARKERS = (
    "คืนนี้", "วันนี้", "ตอนนี้", "จะได้", "จะหลับ", "จะวาง", "จะสบาย",
    "ช่วยให้", "ทำให้", "เริ่มได้", "ทำได้", "ลองทำ", "ลอง",
)


def first_lines(spec: dict, n: int = LINES) -> list:
    ours = spec.get("narration") or []
    if ours:
        return [str(x) for x in ours[:n]]
    out = []
    for ch in spec.get("chapters") or []:
        for line in ch.get("narration") or ch.get("lines") or []:
            out.append(str(line))
            if len(out) >= n:
                return out
    return out


def audit(spec: dict) -> list:
    """Reasons the opening fails. Empty list means it passes."""
    lines = first_lines(spec)
    if not lines:
        return ["no narration to judge"]
    joined = " ".join(lines)
    if not any(m in joined for m in MARKERS):
        return [f"the first {LINES} lines promise nothing the viewer gets tonight: {joined[:90]!r}"]
    if len(lines[0].strip()) < 8:
        return [f"the first line is too thin to hold anyone: {lines[0]!r}"]
    return []


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    fails = audit(spec)
    for f in fails:
        print(f"FAIL: {f}")
    if fails:
        return 1
    print(f"ok: opens with {first_lines(spec)[0][:60]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
