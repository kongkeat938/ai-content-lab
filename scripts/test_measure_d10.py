#!/usr/bin/env python3
"""measure_d10 must not read an empty dataset as a verdict.

Each case below is a way the first version lied:
  * no analytics rows after the posting day -> it printed ALL ZERO (exit 3)
    when the truth was "the data does not exist yet";
  * only SHORTS counted, so a comment click could never register;
  * a query failure had to be BLIND, not a crash.

    python3 scripts/test_measure_d10.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import measure_d10 as m  # noqa: E402

POSTED = "2026-11-27"


class FakeYta:
    """Answers the two query shapes measure_d10 uses."""

    def __init__(self, days=None, sources=None, error=None):
        self.days, self.sources, self.error = days, sources, error
        self.calls = []

    def reports(self):
        return self

    def query(self, **kw):
        self.calls.append(kw)
        return self

    def execute(self):
        if self.error:
            raise self.error
        dims = self.calls[-1].get("dimensions", "")
        if dims == "day":
            return {"rows": [[d, 10] for d in (self.days or [])]}
        return {"rows": [[k, v] for k, v in (self.sources or {}).items()]}


def http_error(status=500):
    import httplib2
    from googleapiclient.errors import HttpError
    resp = httplib2.Response({"status": status})
    resp.reason = "boom"
    return HttpError(resp, b'{"error":{"code":%d,"message":"boom"}}' % status)


def baseline(path, posted=POSTED):
    doc = {"test_comment": {"posted_utc": posted + "T04:52Z"},
           "d10_top5_longforms": [
               {"video_id": "AAAAAAAAAAA", "title": "int shape", "views": 100,
                "shorts_feed_views": 0},
               {"video_id": "BBBBBBBBBBB", "title": "dict shape", "views": 200,
                "shorts_feed_views": {"SUBSCRIBER": 272, "RELATED_VIDEO": 92}}]}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return path


def run(path, yta, extra=()):
    import yt_auth
    import googleapiclient.discovery as discovery
    orig = (yt_auth.load_credentials, discovery.build, yt_auth.TOKEN_PATH)
    yt_auth.load_credentials = lambda *a, **k: object()
    discovery.build = lambda *a, **k: yta
    argv, out, err = sys.argv, io.StringIO(), io.StringIO()
    sys.argv = ["measure_d10.py", "--baseline", path, *extra]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = m.main()
            except SystemExit as exc:
                code = exc.code
            except Exception as exc:                       # noqa: BLE001
                code = f"CRASH {type(exc).__name__}: {exc}"
    finally:
        yt_auth.load_credentials, discovery.build, yt_auth.TOKEN_PATH = orig
        sys.argv = argv
    return code, out.getvalue() + err.getvalue()


CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" -- {detail}" if detail and not ok else ""))


def main() -> int:
    tmp = tempfile.mkdtemp()
    p = baseline(os.path.join(tmp, "b.json"))

    code, out = run(p, FakeYta(days=["2026-11-27"], sources={}))
    check("data stops on the posting day -> exit 2", code == 2, str(code))
    check("says BLIND, not ALL ZERO", "BLIND" in out and "ALL ZERO" not in out, out[-90:])

    code, out = run(p, FakeYta(days=[], sources={}))
    check("no rows at all -> exit 2", code == 2, str(code))

    code, out = run(p, FakeYta(days=["2026-11-27", "2026-11-28"], sources={}))
    check("data present and zero -> exit 3", code == 3, str(code))
    check("names the last day with data", "2026-11-28" in out, out[:90])

    code, out = run(p, FakeYta(days=["2026-11-27", "2026-11-28"],
                               sources={"EXT_URL": 3}))
    check("a comment-link click counts -> exit 0", code == 0, str(code))
    check("names the source that delivered", "EXT_URL=3" in out, out[-90:])

    code, out = run(p, FakeYta(error=http_error()))
    check("query failure -> exit 2 (BLIND)", code == 2, str(code))

    code, out = run(p, FakeYta(days=["2026-11-27", "2026-11-28"], sources={}),
                    extra=["--json"])
    ok = False
    with contextlib.suppress(Exception):
        rows = {r["video_id"]: r for r in json.loads(out)["rows"]}
        ok = rows["BBBBBBBBBBB"]["shorts_before"] == 0
    check("dict-shaped baseline still parses (before=0)", ok, out[-90:])

    ledger = os.path.join(tmp, "readings.jsonl")
    for _ in range(2):
        run(p, FakeYta(days=["2026-11-27", "2026-11-28"], sources={}), extra=["--append", ledger])
    lines = [json.loads(x) for x in open(ledger, encoding="utf-8").read().splitlines()]
    check("ledger appends a line per run", len(lines) == 2, str(len(lines)))
    check("ledger keeps the verdict and the window",
          lines[0]["verdict"].startswith("ALL ZERO") and lines[0]["window"] == ["2026-11-27", "2026-11-28"],
          str(lines[0])[:90])

    bad = CHECKS.count(False)
    print()
    print(f"{len(CHECKS) - bad}/{len(CHECKS)} checks passed" if not bad else f"FAIL: {bad} check(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
