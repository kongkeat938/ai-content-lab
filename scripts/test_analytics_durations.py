#!/usr/bin/env python3
"""The retention KPI must not go blind when the Data API quota is spent.

    python3 scripts/test_analytics_durations.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import analytics  # noqa: E402


def check(label: str, cond: bool, detail: str = "") -> None:
    print(("ok   " if cond else "FAIL ") + label + ("" if cond else f"  [{detail}]"))
    if not cond:
        raise SystemExit(1)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "content"))
        with open(os.path.join(tmp, "content", "ch4_publish.json"), "w", encoding="utf-8") as fh:
            json.dump({"videos": [
                {"key": "a", "video_id": "VIDA", "duration_sec": 989},
                {"key": "b", "video_id": "VIDB", "duration_sec": 45},
                {"key": "c", "duration_sec": 600},
            ]}, fh)
        d = analytics.manifest_durations(tmp)
        check("a published entry's duration comes from the manifest",
              d == {"VIDA": 989.0, "VIDB": 45.0}, str(d))

        calls = []

        def boom(*a, **k):
            calls.append(1)
            raise urllib.error.HTTPError("x", 403, "quota", None, None)

        analytics.urllib.request.urlopen = boom
        out = analytics.durations("tok", ["VIDA", "VIDB"], root=tmp)
        check("known ids never reach the Data API", calls == [] and out == {"VIDA": 989.0, "VIDB": 45.0},
              f"{calls} {out}")

        try:
            analytics.durations("tok", ["VIDA", "UNKNOWN"], root=tmp)
        except urllib.error.HTTPError:
            pass
        else:
            raise SystemExit("FAIL an unknown id must still be asked for, and a 403 must surface")
        check("an unknown id still goes to the API and its 403 surfaces", True)
    print("PASS test_analytics_durations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
