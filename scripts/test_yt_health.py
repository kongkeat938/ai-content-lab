#!/usr/bin/env python3
"""yt_health must refuse to call a channel healthy when it cannot see it.

A health check that only ever prints OK is decoration. These cases pin the two
ways it has to say no: the token belongs to a different account, and the token
is not there at all.

    python3 scripts/test_yt_health.py
"""
from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import yt_health as h  # noqa: E402


class Resource:
    def __init__(self, fn):
        self.fn = fn

    def list(self, **kw):
        return self

    def insert(self, **kw):
        return self

    def query(self, **kw):
        return self

    def execute(self):
        return self.fn()


def fake_build(returned_id):
    def build(*a, **kw):
        def who():
            return returned_id() if callable(returned_id) else returned_id

        import httplib2
        from googleapiclient.errors import HttpError

        def channels_list():
            return {"items": [{"id": who(), "snippet": {"title": "T"}}]}

        def insert():
            resp = httplib2.Response({"status": 404})
            resp.reason = "notFound"
            raise HttpError(resp, b'{"error":{"code":404,"message":"videoNotFound"}}')

        svc = type("Svc", (), {})()
        svc.channels = lambda: Resource(channels_list)
        svc.commentThreads = lambda: Resource(insert)
        svc.reports = lambda: Resource(lambda: {"rows": [["SHORTS", 0]]})
        return svc
    return build


CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" -- {detail}" if detail and not ok else ""))


def run(token_dir, override=None):
    """Every token answers as the channel it was loaded for, unless overridden."""
    import yt_auth
    import googleapiclient.discovery as discovery
    holder = {"id": None}
    orig = (yt_auth.load_credentials, discovery.build, h.token_path)

    def load(channel_id=None, *a, **k):
        holder["id"] = channel_id
        return object()

    yt_auth.load_credentials = load
    discovery.build = fake_build(lambda: override or holder["id"])
    h.token_path = lambda slug: os.path.join(token_dir, f"yt_token_{slug}.json")
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = h.main()
    finally:
        yt_auth.load_credentials, discovery.build, h.token_path = orig
    return code, out.getvalue()


def main() -> int:
    tmp = tempfile.mkdtemp()
    for slug in h.CHANNELS:
        open(os.path.join(tmp, f"yt_token_{slug}.json"), "w").close()

    argv = sys.argv
    sys.argv = ["yt_health.py"]
    try:
        code, out = run(tmp)
        check("all healthy -> exit 0", code == 0, str(code))
        check("prints the matched titles", "all channels healthy" in out, out[-80:])

        code, out = run(tmp, override="UCwrongwrongwrongwrongwo")
        check("wrong account -> exit 2", code == 2, str(code))
        check("names the offending channels", "need attention" in out, out[-80:])
        check("says WRONG ACCOUNT", "WRONG ACCOUNT" in out, out[-120:])

        empty = tempfile.mkdtemp()
        code, out = run(empty)
        check("missing token -> exit 2", code == 2, str(code))
        check("says MISSING", "MISSING" in out, out[-120:])
    finally:
        sys.argv = argv

    bad = CHECKS.count(False)
    print()
    print(f"{len(CHECKS) - bad}/{len(CHECKS)} checks passed" if not bad else f"FAIL: {bad} check(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
