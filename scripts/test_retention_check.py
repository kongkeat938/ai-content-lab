#!/usr/bin/env python3
"""The retention reading must report the cliff, not a flattering average.

The failure this guards: a report that shows a view count and calls the video fine.
`retention_check.py` is fed a fake channel here -- a curve that collapses in the first
two minutes and one that holds -- and has to print the collapse.
"""
from __future__ import annotations

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import retention_check as rc  # noqa: E402

ok = 0
bad = 0


def check(cond: bool, label: str) -> None:
    global ok, bad
    if cond:
        ok += 1
        print("ok  ", label)
    else:
        bad += 1
        print("FAIL", label)


CLIFF = [(i / 100, 1.0 if i == 1 else 0.25 if i == 2 else 0.06) for i in range(1, 101)]
HOLDS = [(i / 100, 1.0 if i == 1 else 0.72 if i == 2 else 0.55) for i in range(1, 101)]


def fake_get(token, url, params):
    if url.endswith("/channels"):
        return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]}
    if url.endswith("/playlistItems"):
        return {"items": [{"contentDetails": {"videoId": "cliff"}},
                          {"contentDetails": {"videoId": "holds"}},
                          {"contentDetails": {"videoId": "empty"}},
                          {"contentDetails": {"videoId": "short"}}]}
    if url.endswith("/videos"):
        return {"items": [
            {"id": "cliff", "contentDetails": {"duration": "PT1H34M"},
             "statistics": {"viewCount": "100"}, "snippet": {"title": "a"}},
            {"id": "holds", "contentDetails": {"duration": "PT1H30M"},
             "statistics": {"viewCount": "500"}, "snippet": {"title": "b"}},
            {"id": "empty", "contentDetails": {"duration": "PT1H20M"},
             "statistics": {"viewCount": "0"}, "snippet": {"title": "d"}},
            {"id": "short", "contentDetails": {"duration": "PT45S"},
             "statistics": {"viewCount": "9000"}, "snippet": {"title": "c"}},
        ]}
    if "youtubeanalytics" in url:
        vid = params["filters"].split("==")[1]
        if params.get("dimensions") == "elapsedVideoTimeRatio":
            return {"rows": [list(p) for p in (CLIFF if vid == "cliff" else HOLDS)]}
        # absolute watch time: cliff 420 min / 100 views = 4.2 min average of a 94-min file
        if vid == "empty":
            return {}          # the curve exists, the watch time does not
        return {"rows": [[420.0, 100]] if vid == "cliff" else [[3000.0, 500]]}
    raise AssertionError(url)


def main() -> int:
    check(rc.seconds("PT1H34M") == 5640, "seconds() reads 1h34m")
    check(rc.seconds("PT45S") == 45, "seconds() reads 45s")
    check(rc.seconds("") == 0, "seconds() of an empty string is 0")
    check(rc.at(CLIFF, 0.02) == 0.25, "at() picks the bucket nearest 2%")
    check(rc.at([], 0.02) is None, "at() of no curve is None, not zero")

    real_get = rc.get
    rc.get = fake_get
    try:
        forms = rc.long_forms("tok")
        check([v["id"] for v in forms] == ["cliff", "holds", "empty"],
              "a 45 s upload is not a long-form")

        os.environ["YT_CH1_REFRESH_TOKEN"] = "tok"
        real_tok = rc.access_token
        rc.access_token = lambda refresh: "tok"
        try:
            import io
            from contextlib import redirect_stdout
            buf = io.StringIO()
            sys.argv = ["retention_check.py", "--slug", "genx",
                        "--quota-log", os.path.join(tempfile.mkdtemp(), "quota.jsonl")]
            with redirect_stdout(buf):
                rc.main()
            out = buf.getvalue()
        finally:
            rc.access_token = real_tok
    finally:
        rc.get = real_get

    check("ratio 2%=0.25" in out, "the collapsing video shows 0.25 at 2%")
    check("ratio 2%=0.72" in out, "the holding video shows 0.72 at 2%")
    check("4.20m" in out, "the report prints the absolute average view duration")
    check("(4.5% of the file)" in out, "and the share of the file that duration is")
    check("the cliff, in absolute minutes" in out, "the cliff is named in minutes, not a ratio")
    check("of viewers leave" not in out,
          "the ratio is NOT reported as a share of viewers -- that is what it is not")
    check("9000" not in out, "the 9,000-view Short is not in a long-form report")

    # regression: a clip with no views in the window must NOT be reported as a 0.00-minute cliff
    check("no data in window" in out, "a zero-view clip is labelled no data, not 0.00 min")
    check("keeps 0.00 min" not in out, "and the false 'keeps 0.00 min' report cannot come back")
    check("lifetime_views=" in out and "d_AVD=" in out,
          "the two windows are labelled apart (lifetime views vs window AVD)")
    check("api: data_calls=" in out, "the run prints what it spent in API calls")

    # the report is not orphaned: the daily rail has to run it and keep the quota log
    wf = open(os.path.join(os.path.dirname(HERE), ".github", "workflows",
                           "counter-ledger.yml"), encoding="utf-8").read()
    check("scripts/retention_check.py" in wf, "the counter-ledger rail runs the report")
    check("--quota-log docs/quota_log.jsonl" in wf, "the rail keeps a quota log")
    check("docs/quota_log.jsonl" in wf.split("Commit the appended measurement")[-1],
          "the quota log is committed with the counter")
    step = wf.split("- name: Measure where long-form viewers leave")[1].split("- name:")[0]
    check("|| true" not in step, "the report step is not silenced with || true")
    check("set -o pipefail" in step,
          "a failing report cannot be hidden by the tee it pipes into")

    print()
    if bad:
        print(f"FAILED ({bad} failure(s))")
        return 1
    print(f"PASS: {ok} checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
