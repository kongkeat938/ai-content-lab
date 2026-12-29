#!/usr/bin/env python3
"""A row a human held must never be retried by the batch.

Measured 2026-12-29: `TERMINAL_STATES` listed blocked/abandoned/retired/missing_source/superseded
but not `held`, and the one held row in ch4's ledger carried no `held_attempts` at all -- so every
run would download its 1.5 GB file, re-review it, and reach the same refusal. That is the loop the
2026-12-14 note in `_publishable` describes, reached by a different state name. The guard has to bite
in both directions: a held row stops, a review retry that still has attempts left still runs.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import publish_batch as pb  # noqa: E402

FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def row(state: str, attempts=None, **extra) -> dict:
    r = {"key": f"k_{state}", "state": state, "video_url": "https://example.invalid/v.mp4"}
    if attempts is not None:
        r["held_attempts"] = attempts
    r.update(extra)
    return r


def test_held_is_terminal() -> None:
    check("a held row with no held_attempts is refused",
          pb._publishable(row("held")) is False)
    check("a held row with held_attempts=0 is refused",
          pb._publishable(row("held", 0)) is False)
    check("a held row with held_attempts=1 is refused",
          pb._publishable(row("held", 1)) is False)
    check("`held` is in TERMINAL_STATES", "held" in pb.TERMINAL_STATES, str(pb.TERMINAL_STATES))


def test_the_fix_does_not_over_reach() -> None:
    """A review retry that has attempts left must still be tried -- that is the other half of it."""
    check("a ready row is publishable", pb._publishable(row("ready")) is True)
    check("a fresh held_unwatched retry is still publishable",
          pb._publishable(row("held_unwatched", 1)) is True)
    check("a spent held_unwatched retry is refused",
          pb._publishable(row("held_unwatched", pb.HELD_MAX_ATTEMPTS)) is False)
    check("an already-live row is refused", pb._publishable(row("ready", video_id="abc123")) is False)


def test_the_queue_excludes_the_held_row() -> None:
    path = os.path.join(ROOT, "content/ch4_publish.json")
    if not os.path.exists(path):
        print("SKIP ch4 ledger not in this checkout")
        return
    vids = json.load(open(path, encoding="utf-8")).get("videos") or []
    held = [v for v in vids if v.get("state") == "held"]
    queue = {v["key"] for v in pb.upload_order(vids)}
    leaked = [v["key"] for v in held if v["key"] in queue]
    check("no held row appears in upload_order", not leaked, str(leaked))
    check("the ready rows still reach the queue",
          all(v["key"] in queue for v in vids if v.get("state") == "ready"))


def test_mutation_guard_bites() -> None:
    """Put the old list back: the held row must become publishable, or the test proves nothing."""
    original = pb.TERMINAL_STATES
    try:
        pb.TERMINAL_STATES = tuple(t for t in original if t != "held")
        leaked = pb._publishable(row("held"))
    finally:
        pb.TERMINAL_STATES = original
    check("removing `held` from TERMINAL_STATES lets the row through (the guard bites)",
          leaked is True)
    check("restored: the held row is refused again", pb._publishable(row("held")) is False)


if __name__ == "__main__":
    test_held_is_terminal()
    test_the_fix_does_not_over_reach()
    test_the_queue_excludes_the_held_row()
    test_mutation_guard_bites()
    print(f"\n{'FAILED: ' + str(len(FAILS)) if FAILS else 'all checks passed'}")
    sys.exit(1 if FAILS else 0)
