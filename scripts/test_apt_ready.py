#!/usr/bin/env python3
"""The install step must survive one slow or failed apt call.

Measured 2026-12-22: `apt-get install` stalled for 420 s, `timeout` killed it (exit
124) and the install was not retried, so two runs on two different rails died in the
same night -- the tests suite and genx's Shorts. This runs the real script against a
fake `sudo` that fails the first install and must then succeed.

    python3 scripts/test_apt_ready.py
"""
from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "apt_ready.sh")

FAKE_SUDO = """#!/usr/bin/env bash
echo "$*" >> "$CALLS"
case "$*" in
  *"apt-get install"*)
    n=$(grep -c "apt-get install" "$CALLS" || true)
    if [ "$n" -lt "${FAIL_TIMES:-1}" ]; then
      echo "simulated mirror stall" >&2
      exit 124
    fi
    ;;
  *"apt-get update"*)
    if [ "${FAIL_UPDATE:-0}" = "1" ]; then exit 100; fi
    ;;
esac
exit 0
"""

fails = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


def run(tmp: str, extra_env: dict) -> tuple[int, str]:
    bin_dir = os.path.join(tmp, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    sudo = os.path.join(bin_dir, "sudo")
    with open(sudo, "w", encoding="utf-8") as fh:
        fh.write(FAKE_SUDO)
    os.chmod(sudo, os.stat(sudo).st_mode | stat.S_IEXEC)
    calls = os.path.join(tmp, "calls.txt")
    open(calls, "w").close()
    env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"],
               CALLS=calls, APT_TIMEOUT="5", APT_RETRY_SLEEP="0", **extra_env)
    r = subprocess.run(["bash", SCRIPT, "ffmpeg"], capture_output=True, text=True,
                       env=env, timeout=180, stdin=subprocess.DEVNULL)
    return r.returncode, open(calls, encoding="utf-8").read()


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        rc, calls = run(tmp, {"FAIL_TIMES": "2"})
        check(rc == 0, "one failed install does not kill the step")
        check(calls.count("apt-get install") == 2, "the install is retried after a failure")
        check("Acquire::http::Timeout=30" in calls,
              "every apt call carries a connection timeout")

    with tempfile.TemporaryDirectory() as tmp:
        rc, calls = run(tmp, {"FAIL_TIMES": "9"})
        check(rc != 0, "a mirror that never answers still fails the step")
        check(calls.count("apt-get install") == 3, "it gives up after three attempts")

    with tempfile.TemporaryDirectory() as tmp:
        rc, calls = run(tmp, {"FAIL_TIMES": "1", "FAIL_UPDATE": "1"})
        check(rc != 0, "a dead update stops before the install")

    src = open(SCRIPT, encoding="utf-8").read()
    check("set -e" not in src, "the script keeps its own error handling")
    print(("PASS: " if not fails else "FAILED: ") + f"{len(fails)} problem(s)")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
