#!/usr/bin/env python3
"""K, 2027-01-02: ak runs one channel (PCSEV), nothing else.

The rule is enforced, not remembered: the active list lives in `content/CHANNELS_ACTIVE.json`,
both publish paths read it, and no enabled workflow may schedule work for a retired channel.

This test can FAIL: it refuses a third channel in the scope file, a retired channel that a publish
path would still upload, and a schedule that fires for a retired channel.
"""
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import channel_scope  # noqa: E402

CHANNELS_PY = os.path.join(HERE, "publish_shorts.py")


def publish_channel_keys() -> list:
    s = open(CHANNELS_PY, encoding="utf-8").read()
    i = s.index("CHANNELS = {")
    return re.findall(r'^    "(\w+)": \{', s[i:], re.M)


def workflows_with_schedule() -> list:
    out = []
    for p in sorted(glob.glob(os.path.join(REPO, ".github", "workflows", "*.yml"))):
        s = open(p, encoding="utf-8").read()
        if re.search(r"^\s{2}schedule:", s, re.M):
            out.append(p)
    return out


def main() -> int:
    fails = 0

    def check(label, cond, detail=""):
        nonlocal fails
        print(("ok   " if cond else "FAIL ") + label + (f" -- {detail}" if detail and not cond else ""))
        fails += 0 if cond else 1

    scope = channel_scope.load()
    active = scope["active"]
    # K, 2027-01-02 18:18Z: "ทำช่อง pcsev ช่องเดียวเท่านั้น" -- one channel, PCSEV. Four
    # sessions flipped this file four ways in fifteen minutes that day, so a second channel
    # has to fail here first.
    check("exactly one channel is active (K: PCSEV only)", len(active) == 1, f"{active}")

    known = set(publish_channel_keys())
    check("every active channel is a publishable channel", set(active) <= known,
          f"active={active} publish_shorts={sorted(known)}")

    retired = [c for c in known if c not in active]
    for slug in retired:
        r = subprocess.run([sys.executable, os.path.join(HERE, "publish_shorts.py"),
                            "--channel", slug, "--dry-run"],
                           capture_output=True, text=True, cwd=REPO)
        check(f"publish_shorts skips retired '{slug}' without uploading",
              r.returncode == 0 and "retired" in (r.stdout + r.stderr),
              f"exit={r.returncode} out={(r.stdout + r.stderr)[-120:]!r}")

    offending = []
    for p in workflows_with_schedule():
        s = open(p, encoding="utf-8").read()
        for slug in retired:
            if re.search(rf"--channel {slug}\b|channel: {slug}\b|\b{slug}\b.*publish", s):
                offending.append((os.path.basename(p), slug))
    check("no scheduled workflow publishes a retired channel", not offending, str(offending))

    check("the retired channel says why it is retired",
          all(scope.get("retired", {}).get(c, "").strip() for c in retired), str(retired))
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
