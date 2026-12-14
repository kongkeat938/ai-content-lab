#!/usr/bin/env python3
"""No rail may call apt-get directly: the image's Microsoft source answers 403.

Measured 2026-12-14 (publish-batch run 49293457739): the genx publish job died in its
install step with exit 100 --

    E: Failed to fetch https://packages.microsoft.com/ubuntu/26.04/prod/dists/resolute/InRelease  403
    E: The repository 'https://packages.microsoft.com/ubuntu/26.04/prod resolute InRelease' is no longer signed.

-- before it read a single manifest entry. scripts/apt_ready.sh drops that source,
bounds each call and retries; this test sweeps the workflow directory (nothing is
hardcoded) and fails on any apt-get that does not go through the helper.
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HELPER = os.path.join(HERE, "apt_ready.sh")

if not os.path.exists(HELPER):
    print("FAIL: scripts/apt_ready.sh is missing -- every rail would call apt-get directly")
    sys.exit(1)

paths = sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")))
bad = []
users = 0
for path in paths:
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if "apt_ready" in line:
                users += 1
            elif re.search(r"\bapt-get\b", line):
                bad.append(f"{os.path.basename(path)}:{n}: {line.strip()}")

for b in bad:
    print(f"FAIL: apt-get called directly (use bash scripts/apt_ready.sh ...): {b}")
if bad:
    sys.exit(1)
if users == 0:
    print("FAIL: no workflow installs through scripts/apt_ready.sh -- the guard proves nothing")
    sys.exit(1)

print(f"OK: {len(paths)} workflows swept, {users} install through scripts/apt_ready.sh")
