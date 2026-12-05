#!/usr/bin/env python3
"""A busy provider must not fail a rail -- measured 2026-12-05.

grow-shorts-pool died on one `gemini-3-flash-preview HTTP 503`, and the keepalive then reported the
rail as a FAULT, so a provider blip read as this repo breaking. `ask()` now retries 5xx/429 with
backoff and still fails at once on a 4xx, which is our mistake and will not heal.

    python3 scripts/test_provider_retry.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import gen_short_scripts  # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


class Fake:
    def __init__(self, code: int | None, payload: dict | None = None):
        self.code, self.payload = code, payload
        self.calls = 0

    def __call__(self, req, timeout=None):
        self.calls += 1
        if self.code:
            raise urllib.error.HTTPError(req.full_url, self.code, "nope", {}, io.BytesIO(b""))
        body = json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(self.payload)}]}}]})
        return io.BytesIO(body.encode())


def main() -> int:
    real_urlopen, real_sleep = gen_short_scripts.urllib.request.urlopen, gen_short_scripts.time.sleep
    gen_short_scripts.time.sleep = lambda _s: None
    try:
        print("a provider blip is retried")
        blip = Fake(503)
        gen_short_scripts.urllib.request.urlopen = blip
        try:
            gen_short_scripts.ask("k", "p", attempts=2)
            check(False, "a permanent 503 still raises")
        except RuntimeError as exc:
            check("503" in str(exc), f"a permanent 503 raises with the reason ({exc})")
        check(blip.calls == len(gen_short_scripts.MODELS) * 2,
              f"every model was tried on both attempts ({blip.calls} calls)")

        flaky = Fake(503)
        good = Fake(None, [{"hook": "x", "lines": ["y"], "cta": "z"}])

        def first_fails_then_works(req, timeout=None):
            return good(req, timeout) if flaky.calls else flaky(req, timeout)

        gen_short_scripts.urllib.request.urlopen = first_fails_then_works
        got = gen_short_scripts.ask("k", "p", attempts=2)
        check(isinstance(got, list) and got[0]["hook"] == "x",
              f"one 503 does not fail the call ({got})")

        print("our own mistake is not retried")
        auth = Fake(403)
        gen_short_scripts.urllib.request.urlopen = auth
        try:
            gen_short_scripts.ask("k", "p", attempts=3)
            check(False, "a 403 raises")
        except RuntimeError as exc:
            check("403" in str(exc), f"a 403 raises ({exc})")
        check(auth.calls == 1, f"a 403 is tried once, not three times ({auth.calls})")
    finally:
        gen_short_scripts.urllib.request.urlopen = real_urlopen
        gen_short_scripts.time.sleep = real_sleep

    print()
    if failures:
        print(f"FAILED ({len(failures)} failures)")
        return 1
    print("provider retry: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
