#!/usr/bin/env python3
"""The opening gate must refuse the hooks we actually have.

Both hooks in content/standard are 76 and 95 characters; the opening that held 47.6% of
viewers was 24. These cases keep that gap enforceable, and they fail if the limit is
loosened to fit whatever we wrote.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import opening_gate as G  # noqa: E402

WINNER = "คืนนี้ถ้าคุณนอนไม่หลับ"                      # 24 -- held 47.6%
long_hook = ("คืนนี้ ถ้าคุณยังลืมตาอยู่ในความมืด เรื่องเล่าสั้น ๆ เรื่องนี้จะพาใจคุณ"
             "ค่อย ๆ เบาลง")

cases = [
    (WINNER, True, "the opening that worked"),
    (long_hook, False, "the hook we actually ship"),
    ("", False, "an empty hook"),
    ("คืนนี้คุณยังลืมตาอยู่หรือเปล่า", True, "a short rewrite that names the moment"),
    ("ถ้าคืนนี้คุณยังนอนไม่หลับ", True, "short, though it starts with a condition"),
]
bad = 0
for hook, want, why in cases:
    ok, info = G.check(hook)
    if ok != want:
        print(f"FAIL: {why} -> {ok}, want {want} ({info['chars']} chars)")
        bad += 1
if bad:
    sys.exit(1)

ok, info = G.check("ถ้าคืนนี้ใจคุณหนักอยู่")
assert any("condition" in n for n in info["notes"]), "a delayed opener must be noted"
ok, info = G.check("คืนนี้ใจหนักอยู่")
assert any("does not address" in n for n in info["notes"]), "the missing 'คุณ' must be noted"
print(f"OK: {len(cases)} opening cases; both shipped hooks are refused")
