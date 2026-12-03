#!/usr/bin/env python3
"""The motion rail must find the queued stories and read a refusal as a refusal.

The failure this guards against is the quiet one: a driver that treats "spacing
the posts out" as a success would report a publish that never happened, and one
that re-picks a published story would post it twice.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import motion_rail as M  # noqa: E402

CHECKS: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f" -- {detail}" if detail and not ok else ""))


def main() -> int:
    manifest = {"shorts": {"motion-201": {"video_id": "abc"}}}
    due = M.pick_due(["content/motion/202.json", "content/motion/201.json",
                      "content/motion/203.json"], manifest)
    check("a story the manifest holds is skipped",
          [os.path.basename(p) for p in due] == ["202.json", "203.json"], str(due))

    import json as _json, tempfile as _tf
    order_dir = _tf.mkdtemp()
    for name in ("a.json", "b.json"):
        with open(os.path.join(order_dir, name), "w", encoding="utf-8") as fh:
            _json.dump({"id": name[0], "hook": f"เรื่องที่ยังไม่เคยเล่าเรื่อง {name}"}, fh,
                       ensure_ascii=False)
    order = M.pick_due([os.path.join(order_dir, "b.json"), os.path.join(order_dir, "a.json")],
                       {"shorts": {}})
    check("the order is stable", [os.path.basename(p) for p in order] == ["a.json", "b.json"], str(order))
    order = M.pick_due([os.path.join(order_dir, "missing.json")], {"shorts": {}})
    check("a story that cannot be read is skipped, not published", order == [], str(order))

    # Measured 2026-12-01: 01-04 were posted by hand and never entered the
    # manifest, so only the live title can stop them being posted again.
    import json, tempfile
    hook = "ปล่อยวางความเครียดก่อนนอน"
    tmpdir = tempfile.mkdtemp()
    story = os.path.join(tmpdir, "01.json")
    with open(story, "w", encoding="utf-8") as fh:
        json.dump({"id": "01", "hook": hook}, fh, ensure_ascii=False)
    due = M.pick_due([story], {"shorts": {}}, (f"{hook} #Shorts",))
    check("a story already spoken on the channel is not due", due == [], str(due))
    due = M.pick_due([story], {"shorts": {}}, ("คืนนี้ลองดื่มน้ำอุ่น #Shorts",))
    check("a different live line does not block it", due == [story], str(due))
    due = M.pick_due([story], {"shorts": {}}, ("",))
    check("an empty title never blocks a story", due == [story], str(due))

    try:
        M.live_titles("dharma", fetch=lambda slug: (_ for _ in ()).throw(RuntimeError("quota")))
        check("a blind channel read raises, so the rail can refuse", False, "no raise")
    except RuntimeError:
        check("a blind channel read raises, so the rail can refuse", True)

    check("a live URL reads as live", M.classify("  live: https://youtu.be/abc\n") == "live")
    check("a dry run is its own verdict, not an error",
          M.verdict_for("standard: PASS {...}", dry_run=True) == "dry")
    check("a dry run still reports a refusal as a refusal",
          M.verdict_for("spacing the posts out", dry_run=True) == "refused")
    check("without dry-run, silence about the upload is an error",
          M.verdict_for("standard: PASS {...}", dry_run=False) == "error")
    check("the 2 h gap reads as a refusal",
          M.classify("only 0.2h since the last post (need 2.0h) -- spacing the posts out") == "refused")
    check("a cap stop reads as a refusal",
          M.classify("3 uploads in the last 24h, the cap is 3 -- refusing") == "refused")
    check("a build error is an error",
          M.classify("RuntimeError: build failed: ffprobe missing") == "error")
    check("an exhausted bed pool reads as a refusal, not an error",
          M.classify("no unused bed left in assets/music -- holding 01") == "refused")
    check("a refusal is not read as live by the URL in the story",
          M.classify("story https://example.com\nspacing the posts out") == "refused")

    # 2026-12-03: the rail picked content/motion/03.json (genre genx) for dharma,
    # publish_motion exited on the mismatch, and the rail failed three runs in a row.
    import json
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, genre in (("mine", "dharma"), ("theirs", "genx")):
            path = os.path.join(tmp, f"{name}.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"genre": genre, "hook": "hook " + name}, fh)
            paths.append(path)
        due = M.pick_due(sorted(paths), {}, (), channel="dharma")
        check("a story written for another channel is not picked",
              [os.path.basename(p) for p in due] == ["mine.json"], str(due))
        check("the same list without a channel still holds both",
              len(M.pick_due(sorted(paths), {}, ())) == 2)

    # A unit test that never calls main() cannot catch a NameError in main(). This one
    # does: it runs the driver in dry-run mode with the network stubbed out, so the
    # wiring is exercised without publishing anything.
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ)
        env["PYTHONPATH"] = HERE
        stub = os.path.join(tmp, "stub_site")
        os.makedirs(stub)
        with open(os.path.join(stub, "sitecustomize.py"), "w", encoding="utf-8") as fh:
            fh.write("import motion_rail\nmotion_rail.live_titles = lambda slug, "
                     "fetch=None: ()\n")
        env["PYTHONPATH"] = stub + os.pathsep + HERE
        r = subprocess.run([sys.executable, os.path.join(HERE, "motion_rail.py"),
                            "--channel", "dharma", "--dry-run", "--per-run", "0"],
                           capture_output=True, text=True, env=env, cwd=ROOT,
                           stdin=subprocess.DEVNULL, timeout=120)
        check("main() runs end to end in dry-run without crashing",
              "NameError" not in r.stderr and "Traceback" not in r.stderr,
              r.stderr[-300:])

    bad = CHECKS.count(False)
    print(f"\n{len(CHECKS) - bad}/{len(CHECKS)} checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
