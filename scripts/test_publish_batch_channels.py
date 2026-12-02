#!/usr/bin/env python3
"""Every channel that builds long-form must have a rail that can publish it.

Measured 2026-12-02: genx-longform.yml finished a 69.8-minute file and wrote it to
content/ch1_publish.json as state "ready" -- and publish-batch.yml only ever read
and committed content/ch2_publish.json with dharma's token, so nothing on this
repo could ever have put that video on the channel. The entry would have sat in
the manifest forever and the build would have looked like a success.

The guard is a join, not a list: for each channel manifest that has a "ready"
entry, some workflow must name that manifest AND carry that channel's token.
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WF = os.path.join(ROOT, ".github", "workflows")
TOKEN_FOR = {"dharma": "YT_CH2_REFRESH_TOKEN", "genx": "YT_CH1_REFRESH_TOKEN"}
MANIFEST_FOR = {"dharma": "content/ch2_publish.json", "genx": "content/ch1_publish.json"}


def workflows() -> dict[str, str]:
    return {n: open(os.path.join(WF, n), encoding="utf-8").read()
            for n in os.listdir(WF) if n.endswith(".yml")}


def problems() -> list[str]:
    out: list[str] = []
    wfs = workflows()
    for channel, manifest in MANIFEST_FOR.items():
        path = os.path.join(ROOT, manifest)
        if not os.path.exists(path):
            out.append(f"{channel}: {manifest} is missing")
            continue
        man = json.load(open(path, encoding="utf-8"))
        if man.get("channel_slug") != channel:
            out.append(f"{manifest} says channel_slug={man.get('channel_slug')!r}, expected {channel!r}")
        ready = [v for v in man.get("videos", []) if v.get("state") == "ready" and not v.get("video_id")]
        # The token must be wired into an env block, not merely named in the
        # matrix: measured 2026-12-02, the matrix said YT_CH1_REFRESH_TOKEN while
        # the Publish step only exported the ch2 one, and the genx job died with
        # "Missing credentials" on its first real run.
        wired = f"{TOKEN_FOR[channel]}: ${{{{ secrets.{TOKEN_FOR[channel]} }}}}"
        publishers = [n for n, src in wfs.items()
                      if manifest in src and wired in src
                      and "publish_batch.py" in src]
        if not publishers:
            out.append(f"{channel}: nothing publishes {manifest} -- a build would sit in "
                       f"\"ready\" forever ({len(ready)} ready now)")
        elif len(publishers) > 1:
            out.append(f"{channel}: {len(publishers)} rails publish {manifest} ({publishers}); "
                       f"two writers can double-upload")
    return out


def main() -> int:
    bad = problems()
    if bad:
        for b in bad:
            print("FAIL:", b)
        return 1
    print("OK: every channel's long-form manifest has exactly one rail that can publish it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
