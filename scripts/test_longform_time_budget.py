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
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETUP_MINUTES = 15
HOSTED_JOB_CEILING = 360  # a GitHub-hosted job cannot run longer than six hours
LEDGER = os.path.join(ROOT, "docs", "night-runs.json")
LONG_RUN_MINUTES = 60  # below this, fixed cost (checkout/deps/model download) dominates


def measured_rate() -> float:
    """Worst observed runner-minutes per content-minute, over real long builds.

    A 30-min build costs 86 min mostly because of fixed setup, so using it to budget a
    120-min build over-estimates by ~50% and blocks a build that fits. The rate comes
    from `docs/night-runs.json`, which records live run durations.
    """
    try:
        runs = json.load(open(LEDGER, encoding="utf-8"))["runs"]
    except (OSError, KeyError, ValueError) as exc:
        raise SystemExit(f"FAIL: no measured build ledger at {LEDGER} ({exc})")
    long = [r for r in runs if r.get("conclusion") == "success"
            and r.get("minutes", 0) >= LONG_RUN_MINUTES]
    if not long:
        raise SystemExit(f"FAIL: no successful build of >= {LONG_RUN_MINUTES} min in "
                         f"{LEDGER}; the budget would be a guess")
    for r in long:
        if r["runner_min"] > HOSTED_JOB_CEILING:
            raise SystemExit(f"FAIL: run {r['run_id']} took {r['runner_min']} min, past "
                             f"the {HOSTED_JOB_CEILING}-min hosted ceiling")
    rate = max(r["runner_min"] / r["minutes"] for r in long)
    # A build that was cancelled at the wall is a lower bound on the rate, not a
    # failed sample to discard: measured 2026-12-02, a 120-min build that had once
    # finished in 238.6 min was still running at 330 and got cancelled. Averaging
    # only the survivors is what let that happen.
    for r in runs:
        if r.get("conclusion") != "success" and r.get("minutes"):
            rate = max(rate, r["runner_min"] / r["minutes"])
    if rate < 1.0:
        raise SystemExit(f"FAIL: measured {rate:.2f} runner-min per content-min is "
                         f"unbelievable for a 4K build; the ledger is wrong")
    return rate


def read_lengths(wf: str) -> list:
    vals = [int(v) for v in re.findall(r"inputs\.minutes\s*\|\|\s*['\"](\d+)['\"]", wf)]
    m = re.search(r'minutes:\n(?:\s+description:.*\n)?\s+default:\s*"(\d+)"', wf)
    if m:
        vals.append(int(m.group(1)))
    if not vals:
        raise SystemExit("FAIL: no minutes length found in the workflow")
    return sorted(set(vals))


def read_cap(wf: str) -> int:
    """The longest length the workflow itself refuses to run.

    A rail may first test `"$MIN" -gt 0` to tell "auto" from "a request" (0 = the
    narration's own length, added 2026-12-16); the cap is the largest bound it
    compares the length against, not the first one.
    """
    found = [int(v) for v in re.findall(r'"\$MIN"\s*-gt\s*(\d+)', wf)]
    if not found:
        raise SystemExit("FAIL: no length cap in the workflow; a rail that takes a "
                         "free length can be cancelled mid render")
    return max(found)


def read_timeout(wf: str) -> int:
    m = re.search(r"timeout-minutes:\s*(\d+)", wf)
    if not m:
        raise SystemExit("FAIL: no timeout-minutes on the job")
    return int(m.group(1))


def fits(minutes: int, budget: int, rate: float) -> bool:
    return budget >= minutes * rate + SETUP_MINUTES


def check(name: str, rate: float) -> str:
    wf = open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8").read()
    lengths, budget = read_lengths(wf), read_timeout(wf)
    cap = read_cap(wf)
    measured = [r["minutes"] for r in
                json.load(open(LEDGER, encoding="utf-8"))["runs"]
                if r.get("conclusion") == "success"]
    if cap > max(measured):
        raise SystemExit(
            f"FAIL: {name} accepts up to {cap} min but no build that long has been "
            f"measured (longest success: {max(measured)} min); measure one before "
            f"raising the cap")
    over = [n for n in lengths if n > cap]
    if over:
        raise SystemExit(
            f"FAIL: {name} can request {max(over)} min but only refuses above {cap}")
    over = [n for n in lengths if not fits(n, budget, rate)]
    if over:
        need = max(over) * rate + SETUP_MINUTES
        raise SystemExit(
            f"FAIL: {name} can build a {max(over)}-min video but the job only has "
            f"{budget} min; it needs >= {need:.0f} min (measured "
            f"{rate:.2f} min of runner per content minute)")
    longest = cap * rate + SETUP_MINUTES
    # Against the job's own budget, not the 6-hour platform ceiling: a length that
    # needs more than its job can give is cancelled mid render either way.
    if longest > budget:
        raise SystemExit(
            f"FAIL: {name} accepts up to {cap} min, which needs ~{longest:.0f} min of "
            f"runner at the worst measured rate -- more than its own {budget}-min job")
    return (f"ok   {name}: lengths {lengths} (cap {cap} ~ {longest:.0f} min of runner) "
            f"inside a {budget}-min job")


def main() -> int:
    rate = measured_rate()
    # the guard must be able to fail: a job that cannot finish its own default is a bug
    if fits(120, 120, rate):
        raise SystemExit("FAIL: the reversed case would pass; the guard checks nothing")
    print(f"ok   the reversed case (120-min video, 120-min job) is rejected at "
          f"{rate:.2f} runner-min per content-min")
    # Both rails that render a long-form 4K on a hosted runner. Measured
    # 2026-12-02: genx-longform still carried the old 2.33 / 120-min rule after
    # night-compilation was fixed, because this loop only looked at one file.
    for name in ("night-compilation.yml", "genx-longform.yml"):
        print(check(name, rate))
    return 0


if __name__ == "__main__":
    sys.exit(main())
