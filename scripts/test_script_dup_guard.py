#!/usr/bin/env python3
"""The duplicate guard must pass a new script and refuse a copy -- and must say BLIND, not pass.

Calibrated 2026-12-28 against the repository's own corpus: 60 random scripts scored a worst-case
similarity of min 0.053, median 0.182, p90 0.222, max 0.254, so the 0.35 default leaves a 0.10
margin above anything the channel has legitimately published twice, and a verbatim copy scores 1.0.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_dup_guard as G  # noqa: E402

A = ("ในภาพจิตรกรรมฝาผนังรอบพระอุโบสถวัดพระแก้วมีตอนหนึ่งที่คนหยุดดูนานกว่าตอนอื่น "
     "เพราะตัวละครในภาพกำลังทำสิ่งที่คนดูไม่คาดคิด") * 4
B = ("ทองคำเปลวเบาจนลมหายใจก็ปลิวได้ช่างจึงปิดประตูหน้าต่างทุกบานก่อนลงมือ "
     "แล้วใช้ฝ้ายพันปลายพู่กันเพื่อไม่ให้แผ่นทองขาด") * 4
OTHERS = [
    ("กองทัพวานรยกธงขึ้นพร้อมกันที่เชิงกำแพงเมืองลงกาเมื่อแสงแรกของวันตกกระทบยอดปราสาท "
     "เสียงกลองศึกดังต่อเนื่องจนนกในสวนบินหนีไปหมด") * 4,
    ("ช่างเขียนแบ่งผนังออกเป็นช่องเล็ก ๆ แล้วไล่เล่าเรื่องจากซ้ายไปขวาทีละตอน "
     "ผู้ชมจึงต้องเดินตามภาพไม่ใช่ยืนอยู่ที่เดิม") * 4,
    ("สีทองบนผนังไม่ใช่สีทาแต่เป็นแผ่นทองคำเปลวที่ติดทีละแผ่นด้วยน้ำยาง "
     "แสงที่สะท้อนจึงเปลี่ยนไปตามเวลาของวัน") * 4,
    ("ตัวละครเอกในภาพมีขนาดใหญ่กว่าคนอื่นเสมอ แต่ขนาดที่ใหญ่กว่านั้นบอกลำดับความสำคัญ "
     "ไม่ใช่บอกความแข็งแรง") * 4,
    ("เมื่อถึงตอนจบของเรื่องช่างปล่อยพื้นที่ว่างไว้ด้านหนึ่งของผนัง "
     "เพื่อให้คนดูรู้ว่ายังมีตอนต่อไปรออยู่ข้างหน้า") * 4,
]


def main() -> int:
    fails = 0

    def want(label, got, expected):
        nonlocal fails
        ok = got == expected
        print(("ok   " if ok else "FAIL ") + f"{label}: {got}")
        fails += 0 if ok else 1

    corpus = {str(i): t for i, t in enumerate(OTHERS)}
    want("a new script passes", G.check(B, corpus)["verdict"], "pass")
    want("a verbatim copy is refused", G.check(OTHERS[0], corpus)["verdict"], "refuse")
    copied = OTHERS[0][:int(len(OTHERS[0]) * 0.8)] + OTHERS[1][-200:]
    want("an 80% copy is refused", G.check(copied, corpus)["verdict"], "refuse")
    want("a two-script corpus is BLIND, not a pass",
         G.check(OTHERS[0], {str(i): t for i, t in enumerate(OTHERS[:2])})["verdict"], "blind")

    d = tempfile.mkdtemp(prefix="dupguard_")
    for i, text in enumerate(OTHERS):
        open(os.path.join(d, f"{i}.txt"), "w", encoding="utf-8").write(text)
    cand = os.path.join(tempfile.mkdtemp(prefix="dupcand_"), "01_new.txt")
    open(cand, "w", encoding="utf-8").write(B)
    want("cli passes a new script", G.main(["--candidate", cand, "--corpus", d]), 0)
    open(cand, "w", encoding="utf-8").write(OTHERS[2])
    want("cli refuses a copy", G.main(["--candidate", cand, "--corpus", d]), 1)
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
