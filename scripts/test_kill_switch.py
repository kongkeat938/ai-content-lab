#!/usr/bin/env python3
"""STOP must stop the rails that publish, not only the ones that build.

Measured 2026-11-29: `content/STOP` was honoured by the clip builders and by
`watchdog.py` -- and the watchdog rail was retired that day, which left the switch
enforced on nothing that publishes. The kill switch's own docstring already claimed
`publish_shorts` honoured it; it did not (grep found no import). A switch nobody
wired is a promise, not a control, so this guard drives the REAL mains:

  * with the switch on, publish_shorts and publish_batch exit 3 and upload nothing;
  * without it, they run (rc != 3) -- so the guard can FAIL, a blanket "always
    stopped" would be caught here;
  * every uploader the rails reference imports the switch, so a new publisher
    cannot be born outside it;
  * no workflow sets CONTENT_STOP_PATH, the seam a rail could use to talk itself
    out of the switch in CI.

    python3 scripts/test_kill_switch.py
"""
from __future__ import annotations

import contextlib
import io
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import kill_switch  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def run_main(mod, argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    old = sys.argv
    sys.argv = ["x"] + argv
    try:
        with contextlib.redirect_stdout(buf):
            try:
                rc = mod.main()
            except SystemExit as e:
                rc = e.code if isinstance(e.code, int) else 1
    finally:
        sys.argv = old
    return rc, buf.getvalue()


def main() -> int:
    import publish_shorts as ps
    import publish_batch as pb

    with tempfile.TemporaryDirectory() as td:
        stop = os.path.join(td, "STOP")
        os.environ[kill_switch.STOP_ENV] = stop
        try:
            print("the switch is on: nothing publishes")
            open(stop, "w").close()
            for mod, argv, label in ((ps, ["--channel", "dharma"], "publish_shorts"),
                                     (pb, [], "publish_batch")):
                rc, out = run_main(mod, argv)
                check(f"{label} exits 3 (stopped, not success)", rc == 3, f"rc={rc}")
                check(f"{label} uploads nothing while stopped",
                      "uploading" not in out.lower(), out[-160:])

            print("a stop with an expiry lifts by itself")
            open(stop, "w").write("hold tomorrow's uploads\n"
                                  "until=2020-01-01T00:00:00Z\n")
            check("an expired STOP does not stop (no silent channel)",
                  not kill_switch.stopped(), kill_switch.reason())
            rc, _ = run_main(ps, ["--channel", "dharma", "--dry-run", "--per-run", "0"])
            check("publish_shorts runs once the STOP has expired", rc != 3, f"rc={rc}")
            open(stop, "w").write("hold tomorrow's uploads\n"
                                  "until=2999-01-01T00:00:00Z\n")
            check("a STOP that has not expired still stops", kill_switch.stopped())

            print("the switch is off: the rail runs (the guard can FAIL)")
            os.unlink(stop)
            rc, _ = run_main(ps, ["--channel", "dharma", "--dry-run", "--per-run", "0"])
            check("publish_shorts does not exit 3 when no STOP file exists", rc != 3, f"rc={rc}")
        finally:
            os.environ.pop(kill_switch.STOP_ENV, None)

        print("every uploader imports the switch -- swept, not listed by hand")
        uploaders = []
        for name in sorted(os.listdir(HERE)):
            if not name.endswith(".py") or name.startswith("test_"):
                continue
            src = open(os.path.join(HERE, name), encoding="utf-8").read()
            if "videos().insert" in src:
                uploaders.append((name, src))
        check("the sweep found the uploaders", len(uploaders) >= 2, str([u for u, _ in uploaders]))
        # Only the ones a live rail can reach must be wired; the rest are dead code
        # that no workflow names (they are listed here so a revival is a diff away).
        live = set()
        wfdir = os.path.join(ROOT, ".github", "workflows")
        for wf in os.listdir(wfdir):
            src = open(os.path.join(wfdir, wf), encoding="utf-8").read()
            live |= set(re.findall(r"scripts/([a-z_0-9]+)\.py", src))
        for name, src in uploaders:
            if name[:-3] in live:
                check(f"{name} (reachable by a rail) imports kill_switch",
                      "import kill_switch" in src and "require_running(" in src)

        print("no workflow can talk itself out of the switch")
        for wf in sorted(os.listdir(wfdir)):
            src = open(os.path.join(wfdir, wf), encoding="utf-8").read()
            check(f"{wf} does not set {kill_switch.STOP_ENV}", kill_switch.STOP_ENV not in src)

    print()
    if FAILS:
        print(f"FAIL: {len(FAILS)} check(s) failed: {FAILS}")
        return 1
    print("OK: STOP stops the publishing rails, and the guard can fail")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
