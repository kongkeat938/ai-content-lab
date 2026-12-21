#!/usr/bin/env python3
"""Fail if a GitHub workflow is malformed enough that GitHub rejects it.

Measured 2026-11-13: pausing the kongkeat channel (commit b39cdeb) commented out
the cron lines under `schedule:` but left the `schedule:` key in place. A block
whose only content is comments parses as `schedule: null`, and GitHub refuses the
WHOLE workflow: every run of ch4-longform.yml and publish-ch4.yml finished with
`failure` and **0 jobs** (nothing to even log). The pause was correct; the way it
was written silently killed both rails.

A guard that can FAIL: it sweeps every workflow file (never a hardcoded set) and
rejects a `schedule:` key whose block holds no list item (only comments/blank
lines before the next key). Commenting the whole key out (`# schedule:`) is fine
-- the key simply disappears.

It parses by hand on purpose: requirements.txt does not pin PyYAML, so importing
`yaml` would make this guard fail on a runner that lacks it.

    python3 scripts/test_workflow_yaml.py     # exit 0 = every workflow parses clean
"""
from __future__ import annotations

import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")

SCHEDULE = re.compile(r"^(\s*)schedule\s*:\s*(#.*)?$")
TOP_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_.-]*)\s*:(\s|$)")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def check_schedule_block(name: str, text: str) -> list[str]:
    """Return a problem if any `schedule:` block has no list item."""
    problems: list[str] = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = SCHEDULE.match(line)
        if not m:
            continue
        base = len(m.group(1))
        has_item = False
        for nxt in lines[i + 1:]:
            if not nxt.strip() or nxt.lstrip().startswith("#"):
                continue
            # First real line after the key: it belongs to `schedule:` only if it
            # is indented deeper than the key (a `- cron:` list item).
            if _indent(nxt) > base and nxt.lstrip().startswith("-"):
                has_item = True
            break
        if not has_item:
            problems.append(
                f"{name}:{i + 1}: `schedule:` has no cron entry (a comment-only "
                "block parses as null and GitHub rejects the whole workflow) -- "
                "comment out the `schedule:` key itself instead"
            )
    return problems


def check_has_on(name: str, text: str) -> list[str]:
    if re.search(r"(?m)^on\s*:", text) or re.search(r"""(?m)^['"]on['"]\s*:""", text):
        return []
    return [f"{name}: no top-level `on:` trigger -- GitHub rejects the workflow"]


def check_duplicate_keys(name: str, text: str) -> list[str]:
    """Return a problem if a top-level key appears twice.

    Measured 2026-12-14: adding a second `concurrency:` block to tests.yml made the
    push produce a failed workflow-validity run with no jobs at all, while this
    guard still said "parse clean" -- YAML keeps the last duplicate and says nothing.
    """
    problems: list[str] = []
    seen: dict[str, int] = {}
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#") or line[0] == " ":
            continue
        m = TOP_KEY.match(line)
        if not m:
            continue
        key = m.group(1)
        if key in seen:
            problems.append(f"{name}:{i}: top-level `{key}:` appears twice (first at line "
                            f"{seen[key]}) -- GitHub rejects the whole workflow")
        else:
            seen[key] = i
    return problems


EXPR_CONTEXT = re.compile(r"\$\{\s*(secrets|github|env|steps|inputs|matrix|needs|runner|job)\b")


def check_expression_braces(name: str, text: str) -> list[str]:
    """A `${{ ... }}` written as `${ ... }` is literal text, not an expression.

    Measured 2026-12-15: four workflows set `GH_TOKEN: ${ secrets.GITHUB_TOKEN }`
    (one brace). GitHub never substitutes that, so `alert_issue.py` saw an empty
    token, printed BLIND, and the `|| true` hid it -- the close-on-recovery step
    could not work, and 30 alert issues stayed open for three days. A guard that
    can FAIL: every `${` that names a context must be a `${{`.
    """
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if EXPR_CONTEXT.search(line) and "${{" not in line:
            out.append(f"{name}:{n}: '{line.strip()[:70]}' is not a GitHub expression "
                       f"(needs ${{{{ ... }}}}, not ${{ ... }}) -- it stays literal")
    return out


def check_selftest_room() -> list[str]:
    """selftest runs the same suite as `tests`, so it needs at least as much wall.

    Measured 2026-12-16..18: selftest carried timeout-minutes: 30 while the suite
    had grown to 31-40 min, so every scheduled run was cancelled at the wall and
    health reported it STALE (97.8 h without a success). The number is not fixed
    here -- it is compared against the workflow that runs the same files.
    """
    def timeout(name: str) -> int | None:
        import yaml
        blob = yaml.safe_load(open(os.path.join(WORKFLOWS, name), encoding="utf-8"))
        for job in (blob.get("jobs") or {}).values():
            if isinstance(job, dict) and job.get("timeout-minutes"):
                return int(job["timeout-minutes"])
        return None

    tests, self_ = timeout("tests.yml"), timeout("selftest.yml")
    if tests and self_ and self_ < tests:
        return [f"selftest.yml gives {self_} min to the same suite tests.yml gives {tests} min"]
    return []


def check_no_retired_theme(name: str, text: str) -> list[str]:
    """The 12-question science sets are retired (K 2026-12-14); no workflow may pick one.

    pcsev-af.yml used to write a science set on every schedule and then set CONTENT to it,
    so a mural build was registered under a science description and the reviewer refused
    it for a mismatch the workflow had created (run 50764052574).
    """
    if not name.endswith("pcsev-af.yml"):
        return []
    bad = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        if "CONTENT=content/ch4_daily_" in line or "CONTENT=content/ch4_solve_" in line:
            bad.append(f"{name}: sets CONTENT to a retired science set: {line.strip()[:70]}")
    if "Require a content set" not in text:
        bad.append(f"{name}: the content-set guard is missing")
    return bad


def main() -> int:
    files = sorted(glob.glob(os.path.join(WORKFLOWS, "*.yml")))
    if not files:
        print("no workflow files found")
        return 1

    problems: list[str] = []
    for path in files:
        name = os.path.relpath(path, ROOT)
        text = open(path, encoding="utf-8").read()
        problems += check_has_on(name, text)
        problems += check_schedule_block(name, text)
        problems += check_duplicate_keys(name, text)
        problems += check_expression_braces(name, text)
        problems += check_no_retired_theme(name, text)

    problems += check_selftest_room()

    if problems:
        print("malformed workflow(s):")
        for p in problems:
            print("  -", p)
        return 1
    print(f"OK: {len(files)} workflows parse clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
