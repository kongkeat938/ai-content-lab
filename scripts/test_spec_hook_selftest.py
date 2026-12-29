#!/usr/bin/env python3
"""Both directions: a greeting is refused, and the hooks that actually held viewers are not."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_spec_hook as T  # noqa: E402


def cases() -> int:
    bad = 0
    greeting = {"sections": [{"text": "สวัสดีครับชาวช่องพีซีเซฟทุกคน เคยสงสัยไหมว่าน้ำแข็งลอยได้อย่างไร"}]}
    fails, _ = T.verdict(greeting)
    good = bool(fails)
    print(("ok   " if good else "FAIL ") + "the channel greeting is refused")
    bad += 0 if good else 1

    winner = {"sections": [{"text": "ถ้าคุณเคยยืนดูจิตรกรรมรามเกียรติ์ที่วัดพระแก้ว แล้วรู้สึกว่าภาพแน่นไปหมด อ่านไม่ออก"}]}
    fails, warns = T.verdict(winner)
    good = not fails and not warns
    print(("ok   " if good else "FAIL ") + f"the 233-second hook passes: {fails}{warns}")
    bad += 0 if good else 1

    runner = {"sections": [{"text": "ในภาพเดียวบนผนังวัดพระแก้ว มีทหารยืนเบียดกันจนแทบไม่มีที่ว่าง"}]}
    fails, _ = T.verdict(runner)
    good = not fails
    print(("ok   " if good else "FAIL ") + "the 178-second hook is not refused for lacking a template")
    bad += 0 if good else 1

    long_hook = {"sections": [{"text": "เรื่องรามเกียรติ์ยาวมาก " * 30}]}
    fails, warns = T.verdict(long_hook)
    good = (not fails) and bool(warns)
    print(("ok   " if good else "FAIL ") + "a long hook warns but does not fail")
    bad += 0 if good else 1

    empty = {"sections": []}
    fails, _ = T.verdict(empty)
    good = bool(fails)
    print(("ok   " if good else "FAIL ") + "an empty spec is refused")
    bad += 0 if good else 1

    return bad


if __name__ == "__main__":
    sys.exit(1 if cases() else 0)
