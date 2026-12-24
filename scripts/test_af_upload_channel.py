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

# A spent read quota must not stop an upload. Measured 2026-12-15 (run 49590757280): the ch4
# shorts rail died on HttpError 403 from channels.list and stayed dead for nine days.
cid = analytics.CHANNELS["kongkeat"][1]
check("BLIND (quota spent) publishes", af_upload.channel_verdict(None, cid) is None)
check("matching channel publishes",
      af_upload.channel_verdict({"items": [{"id": cid}]}, cid) is None)
check("a different channel is refused",
      "not" in (af_upload.channel_verdict({"items": [{"id": "UCother"}]}, cid) or ""))
check("an empty listing is refused",
      af_upload.channel_verdict({"items": []}, cid) is not None)

src = open(os.path.join(HERE, "af_upload.py"), encoding="utf-8").read()
check("a quota 403 is caught, not raised", "403" in src and "except HttpError" in src)
check("no hardcoded token secret", 'os.environ["YT_CH4_REFRESH_TOKEN"]' not in src)
check("the token comes from the map", "token_env_for(a.expect_channel)" in src)
check("the record keeps one list per channel", '"channels" in d' in src)

print(f"\n{'FAILED' if fails else 'PASSED'} ({len(fails)} failures)")
raise SystemExit(1 if fails else 0)
