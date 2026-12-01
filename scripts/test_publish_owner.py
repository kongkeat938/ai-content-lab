#!/usr/bin/env python3
"""PAUSED stops the agent, not AF.

K, 2026-12-01: PCSEV was handed to AF, so content/PAUSED keeps the channel refused for the
agent while AF publishes to it. The bypass has to stay narrow, or --owner af becomes a way
to post to any paused channel: it is allowed only when content/OWNERS.json names the
channel as AF's.

Both checks are deterministic and need no network -- they stop before any upload.
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def run(manifest: str, owner: str) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, os.path.join(HERE, "publish_batch.py"),
                           "--manifest", manifest, "--owner", owner,
                           "--only", "nothing_here", "--dry-run"],
                          capture_output=True, text=True, cwd=ROOT,
                          stdin=subprocess.DEVNULL)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def main() -> int:
    # dharma belongs to the agent: --owner af must not unlock it.
    code, out = run(os.path.join("content", "ch2_publish.json"), "af")
    check("--owner af cannot publish an agent channel", code == 2 and "not AF-owned" in out,
          f"exit {code}: {out[-160:]}")

    # PCSEV belongs to AF but is named in PAUSED: the agent's default run must still refuse.
    code, out = run(os.path.join("content", "ch4_publish.json"), "agent")
    check("the agent still refuses the AF channel", code == 0 and "paused" in out,
          f"exit {code}: {out[-160:]}")

    print()
    if FAILS:
        print(f"FAIL: {len(FAILS)} check(s) failed: {FAILS}")
        return 1
    print("OK: the pause bypass is limited to the channel OWNERS.json gives to AF")
    return 0


if __name__ == "__main__":
    sys.exit(main())
