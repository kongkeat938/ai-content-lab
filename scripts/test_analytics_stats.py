#!/usr/bin/env python3
"""The stats probe must survive a metric name the API does not know.

    python3 scripts/test_analytics_stats.py
"""
from __future__ import annotations

import os
import sys
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import analytics  # noqa: E402


def check(label: str, cond: bool, detail: str = "") -> None:
    print(("ok   " if cond else "FAIL ") + label + ("" if cond else f"  [{detail}]"))
    if not cond:
        raise SystemExit(1)


def main() -> int:
    asked = []

    def fake(token, start, end, metrics, dims="", sort="", max_results=200):
        asked.append(metrics)
        if "impressionBasedCtr" in metrics:
            raise urllib.error.HTTPError("x", 400, "unknown metric", None, None)
        if "impressions,impressionsCtr" in metrics:
            return [["VIDA", 10, 120.0, 40.0, 25.0, 200, 5.0]]
        return [["VIDA", 10, 120.0, 40.0, 25.0]]

    analytics.analytics = fake
    got = analytics.video_stats("tok", "2026-12-01", "2026-12-16")
    check("the first spelling is tried, then the second",
          len(asked) == 2 and "impressionBasedCtr" in asked[0] and "impressionsCtr" in asked[1],
          str(asked))
    check("the working metric set is recorded with the rows",
          got["metrics"][-1] == "impressionsCtr", str(got["metrics"]))
    check("rows become dicts keyed by metric",
          got["videos"][0]["impressions"] == 200 and got["videos"][0]["impressionsCtr"] == 5.0,
          str(got["videos"]))

    asked.clear()

    def fake2(token, start, end, metrics, dims="", sort="", max_results=200):
        asked.append(metrics)
        raise urllib.error.HTTPError("x", 400, "unknown metric", None, None)

    analytics.analytics = fake2
    try:
        analytics.video_stats("tok", "a", "b")
    except urllib.error.HTTPError:
        pass
    else:
        raise SystemExit("FAIL with no metric set left, the 400 must surface, not return {}")
    check("a total failure surfaces instead of an empty answer", len(asked) == 3, str(asked))
    print("PASS test_analytics_stats")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
