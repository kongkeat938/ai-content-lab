#!/usr/bin/env python3
"""Guard: the uploader must take the token that belongs to the channel it uploads to.

Measured 2026-12-21: `af_upload.py` hardcoded YT_CH4_REFRESH_TOKEN, so a ch1 upload was
refused by its own channel check ("token belongs to UC7g..., not UCI6..."). The mapping
lives once, in analytics.CHANNELS, and this test fails if a second copy appears.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import af_upload  # noqa: E402
import analytics  # noqa: E402

fails = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{' -- ' + detail if detail and not ok else ''}")
    if not ok:
        fails.append(name)


print("upload channel guard")
for slug, (env, cid) in analytics.CHANNELS.items():
    check(f"{slug} maps to {env}", af_upload.token_env_for(cid) == env,
          af_upload.token_env_for(cid))

try:
    af_upload.token_env_for("UCnotarealchannel00000000")
    check("an unmapped channel is refused", False, "no SystemExit")
except SystemExit:
    check("an unmapped channel is refused", True)

src = open(os.path.join(HERE, "af_upload.py"), encoding="utf-8").read()
check("no hardcoded token secret", 'os.environ["YT_CH4_REFRESH_TOKEN"]' not in src)
check("the token comes from the map", "token_env_for(a.expect_channel)" in src)
check("the record keeps one list per channel", '"channels" in d' in src)

print(f"\n{'FAILED' if fails else 'PASSED'} ({len(fails)} failures)")
raise SystemExit(1 if fails else 0)
