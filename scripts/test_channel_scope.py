#!/usr/bin/env python3
"""K, 2027-01-02: ak runs two channels, nothing else.

The rule is enforced, not remembered: the active list lives in `content/CHANNELS_ACTIVE.json`,
both publish paths read it, and no enabled workflow may schedule work for a retired channel.

This test can FAIL: it refuses a third channel in the scope file, a retired channel that a publish
path would still upload, and a schedule that fires for a retired channel.
"""
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import channel_scope  # noqa: E402

CHANNELS_PY = os.path.join(HERE, "publish_shorts.py")


def publish_channel_keys() -> list:
    s = open(CHANNELS_PY, encoding="utf-8").read()
    i = s.index("CHANNELS = {")
    return re.findall(r'^    "(\w+)": \{', s[i:], re.M)


def workflows_with_schedule() -> list:
    out = []
    for p in sorted(glob.glob(os.path.join(REPO, ".github", "workflows", "*.yml"))):
        s = open(p, encoding="utf-8").read()
        if re.search(r"^\s{2}schedule:", s, re.M):
            out.append(p)
    return out


def main() -> int:
    fails = 0

    def check(label, cond, detail=""):
        nonlocal fails
        print(("ok   " if cond else "FAIL ") + label + (f" -- {detail}" if detail and not cond else ""))
        fails += 0 if cond else 1

    scope = channel_scope.load()
    active = scope["active"]
    check("exactly two channels are active", len(active) == 2, f"{active}")

    known = set(publish_channel_keys())
    check("every active channel is a publishable channel", set(active) <= known,
          f"active={active} publish_shorts={sorted(known)}")

    retired = [c for c in known if c not in active]
    for slug in retired:
        r = subprocess.run([sys.executable, os.path.join(HERE, "publish_shorts.py"),
                            "--channel", slug, "--dry-run"],
                           capture_output=True, text=True, cwd=REPO)
        check(f"publish_shorts skips retired '{slug}' without uploading",
              r.returncode == 0 and "retired" in (r.stdout + r.stderr),
              f"exit={r.returncode} out={(r.stdout + r.stderr)[-120:]!r}")

    offending = []
    for p in workflows_with_schedule():
        s = open(p, encoding="utf-8").read()
        for slug in retired:
            if re.search(rf"--channel {slug}\b|channel: {slug}\b|\b{slug}\b.*publish", s):
                offending.append((os.path.basename(p), slug))
    check("no scheduled workflow publishes a retired channel", not offending, str(offending))

    # K, 2027-01-02: "ที่เหลือไม่ต้องมาอัปเดตให้เห็นอีก". The enumerator that fed every report used to
    # return every token in the environment, so a retired channel came back in watch_hours.json,
    # RETENTION.md and the progress issue. Prove it filters even when all four tokens are present.
    saved = {k: os.environ.get(k) for k in ("YT_CH1_REFRESH_TOKEN", "YT_CH2_REFRESH_TOKEN",
                                            "YT_CH3_REFRESH_TOKEN", "YT_CH4_REFRESH_TOKEN")}
    try:
        for k in saved:
            os.environ[k] = "token"
        import ai_label
        names = {env for _n, env, _v in ai_label.channels()}
        retired_envs = {e for e, slug in ai_label.TOKEN_SLUG.items()
                        if slug and slug not in active}
        leaked = retired_envs & names
        check("the channel enumerator skips a retired channel even when its token is set",
              not leaked, f"leaked={sorted(leaked)}")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # A schedule that still names a retired channel is how it reappears in K's feed.
    offenders_txt = []
    for p in workflows_with_schedule():
        body = "\n".join(ln for ln in open(p, encoding="utf-8").read().splitlines()
                          if not ln.lstrip().startswith("#"))
        for slug in retired:
            if re.search(rf"\b{slug}\b", body):
                offenders_txt.append((os.path.basename(p), slug))
    check("no scheduled workflow so much as names a retired channel", not offenders_txt, str(offenders_txt))

    check("the retired channel says why it is retired",
          all(scope.get("retired", {}).get(c, "").strip() for c in retired), str(retired))
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
