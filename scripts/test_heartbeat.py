#!/usr/bin/env python3
"""A disabled rail and a pending run must both be read correctly.

Measured 2026-12-13: `publish-shorts` and `rail-due` were disabled by hand. The
heartbeat printed "paused in GitHub (no clock)" and counted neither as a fault,
so the Shorts feed was dead for 2.5 days while every beat said green. Separately,
GitHub reports a run waiting on a concurrency group as `pending`, which the
heartbeat did not treat as running, so it dispatched over the pending run and
cancelled it.

    python3 scripts/test_heartbeat.py     # exit 0 = a dead rail cannot read as paused
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import heartbeat as H  # noqa: E402


def _run(states: dict[str, str], newest: dict[str, dict]) -> tuple[int, dict]:
    """Run main() against a fake API; return (rc, report)."""
    real_api, real_token = H._api, H.TOKEN
    now = datetime.now(timezone.utc)

    def api(path: str) -> dict:
        if path.startswith("/actions/workflows?"):
            return {"workflows": [{"path": f".github/workflows/{wf}", "state": st}
                                  for wf, st in states.items()]}
        if path.startswith("/commits?"):
            return [{"sha": "head"}]
        wf = path.split("/workflows/")[1].split("/")[0]
        return {"workflow_runs": [newest.get(wf, {
            "status": "completed", "conclusion": "success",
            "created_at": now.isoformat(), "head_sha": "head"})]}

    H._api, H.TOKEN = api, "test"
    out = os.path.join(tempfile.mkdtemp(prefix="heartbeat_"), "hb.json")
    real_argv = sys.argv
    sys.argv = ["heartbeat.py", "--json", out]
    try:
        rc = H.main()
        return rc, json.load(open(out, encoding="utf-8"))
    finally:
        H._api, H.TOKEN, sys.argv = real_api, real_token, real_argv


def main() -> int:
    bad = []
    old = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()

    # 1. An unexplained disable is a fault, not a pause.
    rc, rep = _run({"publish-shorts.yml": "disabled_manually"}, {})
    if rc == 0 or "publish-shorts.yml" not in rep["failing"]:
        bad.append("a disabled publish-shorts rail was not reported as a fault "
                   f"(rc={rc}, failing={rep['failing']})")

    # 2. A documented pause is quiet.
    real_ok = dict(H.DISABLED_OK)
    H.DISABLED_OK["publish-shorts.yml"] = "test pause"
    try:
        rc, rep = _run({"publish-shorts.yml": "disabled_manually"}, {})
    finally:
        H.DISABLED_OK.clear()
        H.DISABLED_OK.update(real_ok)
    if rc != 0 or rep["failing"]:
        bad.append(f"a documented pause was reported as a fault (rc={rc}, "
                   f"failing={rep['failing']})")

    # 3. A rail that runs often and fails every time is failing, not overdue. On
    #    2026-12-21 publish-shorts failed on a quota for two hours and the wake loop
    #    dispatched it every ~2 minutes, because overdue is measured from the last
    #    SUCCESS and a failure never advances it.
    failing_recently = {"status": "completed", "conclusion": "failure",
                        "created_at": (datetime.now(timezone.utc)
                                       - timedelta(minutes=2)).isoformat(),
                        "head_sha": "head"}
    rc, rep = _run({}, {"publish-shorts.yml": failing_recently})
    rows = {r["workflow"]: r for r in rep["rails"]}
    if rows.get("publish-shorts.yml", {}).get("state") != "failing":
        bad.append("a rail failing 2 minutes ago was not read as failing "
                   f"(state={rows.get('publish-shorts.yml', {}).get('state')})")

    # 4. A pending run (waiting on concurrency) is awake; dispatching would cancel it.
    pending = {"status": "pending", "conclusion": None,
               "created_at": old, "head_sha": "head"}
    rc, rep = _run({}, {"publish-shorts.yml": pending})
    rows = {r["workflow"]: r for r in rep["rails"]}
    if rows.get("publish-shorts.yml", {}).get("state") != "running":
        bad.append("a pending run was not read as running: "
                   f"{rows.get('publish-shorts.yml')}")
    if "publish-shorts.yml" in rep["asleep"] or rc != 0:
        bad.append(f"a pending run was treated as overdue (rc={rc}, "
                   f"asleep={rep['asleep']})")

    # 4. A failing rail is retried at most once an hour, even when HEAD keeps moving:
    # measured 2026-12-22, the rails committed every couple of minutes, so "the commit
    # moved" was always true and a failing rail was woken on every beat.
    hb = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "heartbeat.py"),
              encoding="utf-8").read()
    if "and h >= 1.0" not in hb:
        bad.append("a failing rail is re-dispatched on every beat with no hourly bound")

    for b in bad:
        print(f"FAIL: {b}")
    if bad:
        return 1
    print("OK: an unexplained disable is a fault, a documented pause is quiet, "
          "and a pending run is never doubled")
    return 0


if __name__ == "__main__":
    sys.exit(main())
