#!/usr/bin/env python3
"""A blind heartbeat must REFUSE, and a stale report must never be read as green."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import brain_wake  # noqa: E402


class FakeProc:
    def __init__(self, rc, text=""):
        self.returncode = rc
        self.stdout = text
        self.stderr = ""


def run_with(rc, writer, text=""):
    real = subprocess.run
    subprocess.run = lambda *a, **k: (writer(a[0][-1]) if writer else None) or FakeProc(rc, text)
    try:
        return brain_wake.heartbeat_state()
    finally:
        subprocess.run = real


def test_a_red_latest_run_is_a_fault():
    """The detector must be able to fail, or it is decoration."""
    from datetime import datetime, timedelta, timezone
    import brain_wake as b
    now = datetime.now(timezone.utc)
    runs = [
        {"workflow_id": 1, "name": "publish-batch", "status": "completed", "conclusion": "failure",
         "created_at": (now - timedelta(minutes=5)).isoformat(), "html_url": "u1"},
        {"workflow_id": 2, "name": "tests", "status": "completed", "conclusion": "success",
         "created_at": (now - timedelta(minutes=6)).isoformat(), "html_url": "u2"},
        # an old red run that was later fixed must not be reported
        {"workflow_id": 2, "name": "tests", "status": "completed", "conclusion": "failure",
         "created_at": (now - timedelta(hours=9)).isoformat(), "html_url": "u3"},
    ]
    got = b.latest_failures(runs, now - timedelta(hours=12))
    names = [g["name"] for g in got]
    assert names == ["publish-batch"], names
    assert b.latest_failures([], now - timedelta(hours=12)) == []
    print("OK a red latest run is a fault; a fixed one is not")


def test_failing_rails_are_not_asleep():
    """A rail that ran and failed is 'failing', not 'asleep after a dispatch'.

    Measured 2026-12-06: genx-longform and night-compilation failed on d17bd97.
    heartbeat.py put them in `asleep`, so the keepalive reported 'rails still asleep
    after a dispatch' every hour even though it deliberately did not dispatch them.
    """
    import brain_wake as b
    real_hb, real_orphan = b.heartbeat_state, b.orphan_state
    b.heartbeat_state = lambda: {"rails": [], "asleep": [], "failing": ["genx-longform.yml"]}
    b.orphan_state = lambda: []
    try:
        snap = b.snapshot()
        prompt = b.build_prompt(snap)
    finally:
        b.heartbeat_state, b.orphan_state = real_hb, real_orphan
    assert snap["rails_asleep"] == [], snap
    assert snap["rails_failing"] == ["genx-longform.yml"], snap
    assert "snapshot is clean" not in prompt.lower(), prompt[:200]
    print("OK failing rails are reported separately from asleep rails")


def test_a_green_channel_that_publishes_nothing_is_a_fault():
    """Measured 2026-12-05: genx was quiet for 37.8h while every rail was green."""
    import tempfile
    from datetime import datetime, timedelta, timezone
    import brain_wake as b

    now = datetime.now(timezone.utc)

    def ledger(base, ch, age_hours):
        body = {"shorts": {"k": {"posted_at": (now - timedelta(hours=age_hours))
                                 .isoformat(timespec="seconds")}}}
        with open(os.path.join(base, ch + "_shorts.json"), "w", encoding="utf-8") as fh:
            json.dump(body, fh)

    real = b.live_last_upload
    b.live_last_upload = lambda key: None   # this test is about the ledger alone
    try:
        _run_ledger_cases(td=tempfile.TemporaryDirectory(), ledger=ledger, b=b)
    finally:
        b.live_last_upload = real
    print("OK a quiet channel is a fault; a fresh one is not; a missing ledger is BLIND")


def _run_ledger_cases(td, ledger, b):
    with td as td:
        ledger(td, "ch1", 30)   # quiet
        ledger(td, "ch2", 2)    # fine
        got = b.channel_silences(content=td)
        assert len(got) == 1 and "genx" in got[0], got

        ledger(td, "ch1", 1)    # both fresh
        assert b.channel_silences(content=td) == [], b.channel_silences(content=td)

        os.remove(os.path.join(td, "ch2_shorts.json"))  # cannot read = blind, not clean
        got = b.channel_silences(content=td)
        assert any("BLIND" in g for g in got), got


def test_live_upload_beats_a_stale_ledger():
    """Measured 2026-12-12: both ledgers were 52h old while the Shorts were live."""
    import tempfile
    from datetime import datetime, timedelta, timezone
    import brain_wake as b

    now = datetime.now(timezone.utc)

    def ledger(base, ch, age_hours):
        body = {"shorts": {"k": {"posted_at": (now - timedelta(hours=age_hours))
                                 .isoformat(timespec="seconds")}}}
        with open(os.path.join(base, ch + "_shorts.json"), "w", encoding="utf-8") as fh:
            json.dump(body, fh)

    real = b.live_last_upload
    try:
        with tempfile.TemporaryDirectory() as td:
            ledger(td, "ch1", 52)
            ledger(td, "ch2", 1)
            b.live_last_upload = lambda key: now - timedelta(hours=1) if key == "ch1" else None
            got = b.channel_silences(content=td)
            assert any("genx ledger is stale" in g for g in got), got
            assert not any("has not published" in g for g in got), got

            # Live and ledger both old: the silence itself is the fault, said plainly.
            b.live_last_upload = lambda key: now - timedelta(hours=40)
            got = b.channel_silences(content=td)
            assert any("genx has not published a Short in 40h" in g for g in got), got

            # No live view: fall back to the ledger, never to "clean".
            b.live_last_upload = lambda key: None
            got = b.channel_silences(content=td)
            assert any("genx has not published a Short in 52h" in g for g in got), got
    finally:
        b.live_last_upload = real
    print("OK a live upload clears a stale ledger; a quiet live channel stays a fault")


def main() -> int:
    fails = []

    # 1. BLIND (exit 2, no file) must be an error that says BLIND, never a green.
    got = run_with(2, None, "BLIND: no GITHUB_TOKEN -- cannot see or wake anything")
    if not str(got.get("error") or "").startswith("BLIND"):
        fails.append("exit 2 was not reported as BLIND: %r" % got)

    # 2. A stale report left by an earlier run must not be trusted when this run is blind.
    stale = "/tmp/brain_wake_hb.json"
    with open(stale, "w", encoding="utf-8") as fh:
        json.dump({"measured_at": "2000-01-01T00:00:00+00:00", "rails": [], "asleep": []}, fh)
    got = run_with(2, None, "BLIND")
    if got.get("error") is None:
        fails.append("stale report was read as green on a blind run: %r" % got)

    # 3. A real report from a live run must pass through.
    def write_report(path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"measured_at": "2026-12-03T12:00:00+00:00", "rails": [], "asleep": []}, fh)

    got = run_with(0, write_report)
    if got.get("error") is not None or "rails" not in got:
        fails.append("a live report was not passed through: %r" % got)

    # 4b. A channel that publishes nothing while every rail is green.
    try:
        test_a_green_channel_that_publishes_nothing_is_a_fault()
    except AssertionError as exc:
        fails.append("silence detector: %s" % exc)

    # 4c. A live upload must clear a stale ledger, and a stale ledger must still be named.
    try:
        test_live_upload_beats_a_stale_ledger()
    except AssertionError as exc:
        fails.append("live-vs-ledger detector: %s" % exc)

    # 4. A rail whose latest run is red is a fault; one that was fixed and re-run green is not.
    try:
        test_a_red_latest_run_is_a_fault()
    except AssertionError as exc:
        fails.append("red-run detector: %s" % exc)

    # 5. A failing rail is not an "asleep" rail; it must be reported separately.
    try:
        test_failing_rails_are_not_asleep()
    except AssertionError as exc:
        fails.append("failing/asleep split: %s" % exc)

    for f in fails:
        print("FAIL", f)
    print("OK test_brain_wake" if not fails else "FAILED test_brain_wake")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())


def test_fresh_ledger_refuses_a_path_outside_the_repo(tmp_path):
    assert brain_wake.fresh_ledger(str(tmp_path / "x_shorts.json")) is None


def test_fresh_ledger_falls_back_when_git_cannot_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(brain_wake, "_FETCHED", True)
    monkeypatch.setattr(brain_wake.subprocess, "run",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("no git")))
    assert brain_wake.fresh_ledger(os.path.join(brain_wake.ROOT, "content", "ch1_shorts.json")) is None
