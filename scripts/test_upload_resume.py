"""A dropped upload chunk is resumed, not turned into a red run.

Measured 2026-12-05: a genx Short passed the upload gate and then died with
BrokenPipeError inside next_chunk(); the whole rail went red for a network blip
and the clip was not published. The loop now resumes and gives up only after
`tries` lost chunks.
"""
from __future__ import annotations

import sys
import time

import publish_shorts as ps

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


class Flaky:
    def __init__(self, drops: int) -> None:
        self.drops = drops
        self.calls = 0

    def next_chunk(self):
        self.calls += 1
        if self.calls <= self.drops:
            raise BrokenPipeError(32, "Broken pipe")
        return None, {"id": "abc"}


class Dead:
    def __init__(self) -> None:
        self.calls = 0

    def next_chunk(self):
        self.calls += 1
        raise TimeoutError("read timed out")


def main() -> int:
    slept: list[float] = []
    real_sleep = time.sleep
    time.sleep = lambda s: slept.append(s)  # noqa: ARG005 - no real waiting
    try:
        req = Flaky(drops=2)
        got = ps.upload_with_resume(req)
        check(got == {"id": "abc"}, "a resumed upload returns the response")
        check(req.calls == 3, f"it retried the lost chunks (calls {req.calls})")
        check(slept == [2, 4], f"it backed off between tries (waited {slept})")

        dead = Dead()
        raised = ""
        try:
            ps.upload_with_resume(dead, tries=3)
        except TimeoutError:
            raised = "TimeoutError"
        check(raised == "TimeoutError", "a connection that never comes back still fails")
        check(dead.calls == 4, f"it gave up after tries+1 attempts (calls {dead.calls})")
    finally:
        time.sleep = real_sleep

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)} failure(s))")
        return 1
    print("PASS: a lost chunk is resumed, a dead one still fails")
    return 0


if __name__ == "__main__":
    sys.exit(main())
