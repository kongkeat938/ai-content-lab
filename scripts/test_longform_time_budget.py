#!/usr/bin/env python3
"""A long-form build must fit inside the job that runs it.

Measured 2026-11-28: `night-compilation` defaulted to a 120-minute video and its job
had a 120-minute limit. The dispatched run started rendering at 07:48Z and was
cancelled by the limit at 09:47Z, still inside "Build and verify" -- so the default
length could never publish, and every long-form attempt looked like a failure for a
reason nobody could see in the log.

Measured again the same day on run 46150905881: a 30-minute build rendered its 30
minutes of cards in 19 min (0.62 min of runner per content minute), and the xfade
merge then needs one further pass over the whole timeline because it is bounded to
six 4K streams at a time (each extra stream costs ~0.41 GB; a single 30-input chain
died at 15.9 GB). So the job budget must cover about 2x the video length, plus setup.

Every length the workflow can ask for is swept -- the input default and any
`inputs.minutes || '<n>'` fallback -- because the fallback is what runs when the
dispatching caller leaves the field blank.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDER_PER_MINUTE = 3.0   # measured 2026-11-28: a 30-min build took 86 min end to end
SETUP_MINUTES = 15
HOSTED_JOB_CEILING = 360  # a GitHub-hosted job cannot run longer than six hours


def read_lengths(wf: str) -> list:
    vals = [int(v) for v in re.findall(r"inputs\.minutes\s*\|\|\s*['\"](\d+)['\"]", wf)]
    m = re.search(r'minutes:\n(?:\s+description:.*\n)?\s+default:\s*"(\d+)"', wf)
    if m:
        vals.append(int(m.group(1)))
    if not vals:
        raise SystemExit("FAIL: no minutes length found in the workflow")
    return sorted(set(vals))


def read_cap(wf: str) -> int:
    """The longest length the workflow itself refuses to run."""
    m = re.search(r'"\$MIN"\s*-gt\s*(\d+)', wf)
    if not m:
        raise SystemExit("FAIL: no length cap in the workflow; a rail that takes a "
                         "free length can be cancelled mid render")
    return int(m.group(1))


def read_timeout(wf: str) -> int:
    m = re.search(r"timeout-minutes:\s*(\d+)", wf)
    if not m:
        raise SystemExit("FAIL: no timeout-minutes on the job")
    return int(m.group(1))


def fits(minutes: int, budget: int) -> bool:
    return budget >= minutes * RENDER_PER_MINUTE + SETUP_MINUTES


def check(name: str) -> str:
    wf = open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8").read()
    lengths, budget = read_lengths(wf), read_timeout(wf)
    cap = read_cap(wf)
    over = [n for n in lengths if n > cap]
    if over:
        raise SystemExit(
            f"FAIL: {name} can request {max(over)} min but only refuses above {cap}")
    over = [n for n in lengths if not fits(n, budget)]
    if over:
        need = max(over) * RENDER_PER_MINUTE + SETUP_MINUTES
        raise SystemExit(
            f"FAIL: {name} can build a {max(over)}-min video but the job only has "
            f"{budget} min; it needs >= {need:.0f} min (measured "
            f"{RENDER_PER_MINUTE:.1f} min of runner per content minute)")
    longest = cap * RENDER_PER_MINUTE + SETUP_MINUTES
    if longest > HOSTED_JOB_CEILING:
        raise SystemExit(
            f"FAIL: {name} accepts up to {cap} min, which needs ~{longest:.0f} min of "
            f"runner -- past the {HOSTED_JOB_CEILING}-min ceiling of a hosted job")
    return (f"ok   {name}: lengths {lengths} (cap {cap} ~ {longest:.0f} min of runner) "
            f"inside a {budget}-min job")


def main() -> int:
    # the guard must be able to fail: a job that cannot finish its own default is a bug
    if fits(120, 120):
        raise SystemExit("FAIL: the reversed case would pass; the guard checks nothing")
    print("ok   the reversed case (120-min video, 120-min job) is rejected")
    for name in ("night-compilation.yml", "genx-longform.yml"):
        print(check(name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
