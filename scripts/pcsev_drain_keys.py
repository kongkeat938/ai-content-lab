#!/usr/bin/env python3
"""Which ch4 rows are waiting to be published?

A row is waiting when it is `state=ready` and has no `video_id`: a build wrote the
render and the release asset, and no upload has happened yet.

This lives in a file, not inline in the workflow, because 2026-12-24 showed why:
pcsev-drain.yml carried the same two snippets inline, one of them closed a
generator with a `)` too many, YAML was clean, and nothing local ever parsed the
code -- the run failed at 04:30Z with `SyntaxError` after publishing nothing.
A file is testable (`scripts/test_pcsev_drain_keys.py`); a YAML heredoc is not.

    python3 scripts/pcsev_drain_keys.py --manifest content/ch4_publish.json --list
    python3 scripts/pcsev_drain_keys.py --manifest content/ch4_publish.json --count
"""
from __future__ import annotations

import argparse
import json
import sys


def rows(manifest: dict) -> list[dict]:
    return [e for e in (manifest.get("videos") or manifest.get("entries") or [])
            if isinstance(e, dict)]


def waiting(manifest: dict) -> list[dict]:
    return [e for e in rows(manifest) if e.get("key") and e.get("state") == "ready"
            and not e.get("video_id")]


# A row in one of these states has had its decision made; retrying it every run is the
# defect that kept a dharma job red for nine runs (2026-12-14).
TERMINAL = ("blocked", "abandoned", "retired", "missing_source", "superseded")


def unfinished(manifest: dict) -> list[dict]:
    """Rows that are neither live nor retired -- the honest denominator for "did it work".

    Measured 2026-12-24: three ready rows were held by the review gate ("BLIND: ffprobe
    is not installed"), which moved them out of `state=ready`, so a drain that counted
    only ready rows reported nothing left to do and exited green. A held row is not a
    published row.
    """
    return [e for e in rows(manifest) if e.get("key") and not e.get("video_id")
            and e.get("state") not in TERMINAL]


def classify(codes: list[int], ready_left: int) -> tuple[int, str]:
    """Should the drain run be green? Returns (exit_code, why).

    `codes` are publish_batch's exits for this run: 0 published or nothing to do, 3 waiting
    for a known window (the one-a-day floor, the upload cap), anything else failed.

    Measured 2026-12-24: the drain went red at 11:30, 12:49 and 14:04Z because two rows were
    held by the one-a-day floor -- the floor working, reported as a fault every three hours.
    A permanent red is how a real quota block hides; this separates the two.
    """
    failed = [c for c in codes if c not in (0, 3, 4)]
    waiting_for_window = [c for c in codes if c == 3]
    refused = [c for c in codes if c == 4]
    if refused and not failed:
        # publish_batch exits 4 when the review gate refused a file: the row is recorded held
        # with its reasons, and the way forward is a fresh render, not another upload. That is
        # the gate doing its job, so it must not paint the rail red -- but it is never silent.
        return 0, (f"{len(refused)} row(s) refused by the review gate -- recorded held with the "
                   f"reviewer's reasons; the producer needs a fresh render, not a retry")
    if failed:
        return 1, (f"{len(failed)} attempt(s) failed (exit {sorted(set(failed))}) -- "
                  f"read their output; a quota 403 or a broken upload looks like this")
    if ready_left and not waiting_for_window:
        return 1, (f"{ready_left} row(s) still ready and no attempt said why -- nothing was tried "
                   f"(check that the row is in --list)")
    if ready_left:
        return 0, (f"{ready_left} row(s) waiting for the next window -- the one-a-day floor or the "
                   f"upload cap; the Bangkok day turns at 17:00Z")
    return 0, "nothing is waiting"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="content/ch4_publish.json")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true", help="space-separated keys")
    g.add_argument("--count", action="store_true", help="how many rows are waiting")
    g.add_argument("--unfinished", action="store_true",
                   help="one line per row neither published nor retired")
    g.add_argument("--unfinished-count", action="store_true", help="how many of those")
    g.add_argument("--classify", action="store_true",
                   help="decide whether this run is green (needs --codes and --ready-left)")
    ap.add_argument("--codes", default="", help="space-separated publish_batch exit codes")
    ap.add_argument("--ready-left", type=int, default=0, dest="ready_left")
    args = ap.parse_args(argv)

    if args.classify:
        codes = [int(c) for c in args.codes.split()] if args.codes.strip() else []
        rc, why = classify(codes, args.ready_left)
        print(why)
        return rc

    manifest = json.load(open(args.manifest, encoding="utf-8"))
    if args.unfinished_count:
        print(len(unfinished(manifest)))
        return 0
    if args.unfinished:
        for e in unfinished(manifest):
            print(f"{e['key']}\t{e.get('state')}\t"
                  f"held={e.get('held_attempts') or 0}\t{(e.get('held_reason') or '')[:160]}")
        return 0
    todo = waiting(manifest)
    if args.count:
        print(len(todo))
    else:
        print(" ".join(e["key"] for e in todo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
