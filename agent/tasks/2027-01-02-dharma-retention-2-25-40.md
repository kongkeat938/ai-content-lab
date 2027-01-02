# dharma: ดัน retention นาทีที่ 2 จาก 25% ไป 40%

- at: 2027-01-02 18:31 +0000
- gm model: gemini-flash-latest

## 1. Plan (gm)
### จุดที่ ak คิดผิด
1. **คิดว่าจะแก้ retention นาทีที่ 2 ได้ด้วยการแก้ flow เสียง/dead air อย่างเดียว:** ข้อมูลวัดจริงระบุว่า "คนหลบไปใน 2 นาทีแรกเพราะสิ่งที่ได้ยินไม่ใช่สิ่งที่หัวข้อสัญญา" (Hook mismatch) ต่อให้เสียงไม่กระตุก ถ้าเปิดเรื่องมาไม่ตรงปก คนก็กดออกอยู่ดี
2. **หลงทางกับคลิปยาว 90–120 นาที:** ปัจจุบัน AVD อยู่ที่ 93 วินาที (1.5 นาที) และร่วงเหลือ 4–14% ที่นาที 20 การ compile คลิปยาว 2 ชม. กินเวลา runner 4 ชม./คลิป แต่ได้ watch-hours รวมแค่ 6.9 ชม./เดือน การปั๊มความยาวไม่ได้ชั่วโมงเพิ่มถ้า 2 นาทีแรกพัง

---

### แผนปฏิบัติการ เรียงตาม Watch-hours ที่ได้ต่องาน 1 ชั่วโมง

#### อันดับ 1: บังคับ First 120s Content Lock ใน Script Generator ให้ตรงปกทันที
1. **ทำอะไร:** แก้โค้ด prompt ในการ generate script ธรรมะ 2 นาทีแรก: ห้ามเกริ่นนำ ห้ามขึ้นบทสวดช้า ให้สรุปแก่นธรรมตามชื่อคลิป/Thumbnail ทันทีใน 3 ประโยคแรก
2. **ตัวเลขที่ต้องขยับ:** 2-min retention ของ dharma จากค่าเฉลี่ย 25% ขยับเป็น $\ge 40\%$
3. **วัดผลพิสูจน์ว่าคิดผิด:** อัปโหลดคลิปใหม่ 3 คลิป ถ้ายอด retention นาทีที่ 2 ของคลิปใหม่ยัง $< 30\%$ ภายใน 3 วันหลังลงคลิป แสดงว่าคิดผิด (สาเหตุไม่ได้อยู่ที่เนื้อหาเปิดหัว)
4. **เวลาทำงาน & คน:** 1.5 ชั่วโมง (แก้ prompt + regex validate), ไม่ต้องมีคนเฝ้าหน้าเบราว์เซอร์

#### อันดับ 2: ดัน Voice Track Density สูงสุดใน 120 วินาทีแรก (No Long Join Silence)
1. **ทำอะไร:** เพิ่ม rule ใน `verify_night`: ช่วง 0–120 วินาทีแรก บังคับ speech ratio $\ge 88\%$ และช่วงต่อประโยคห้ามเงียบเกิน 0.8 วินาที (จากเดิมระบบตัดที่ $\le 2.0$ วินาที) เพื่อไม่ให้เกิด dead air หลุดโฟกัส
2. **ตัวเลขที่ต้องขยับ:** อัตรา Drop-off ระหว่างนาทีที่ 1 ถึง 2 ลดลงจากเดิมที่ร่วง 61–83 จุด ให้ร่วงไม่เกิน 40 จุด
3. **วัดผลพิสูจน์ว่าคิดผิด:** ดู Retention curve ของคลิปที่ผ่านเกณฑ์ใหม่ 3 คลิปแรก ถ้ากราฟนาที 1 ไป 2 ยังดิ่งเกิน 50 จุด ภายใน 3 วัน แสดงว่า dead air ไม่ใช่ตัวแปรหลักของการกดออก
4. **เวลาทำงาน & คน:** 1.0 ชั่วโมง (ปรับ config/code audio processing), ไม่ต้องมีคนเฝ้าหน้าเบราว์เซอร์

#### อันดับ 3: ลดความยาว Runner Compilation ลงเหลือ 30–45 นาที เพื่อประหยัด Resource
1. **ทำอะไร:** ปรับความยาว Night compilation จาก 90–120 นาที เหลือ 30–45 นาที (ตัด runner time จาก 4 ชม. เหลือ ~1.5 ชม.) เพื่อให้รอบการทดสอบ hook 2 นาทีแรกทำได้ถี่ขึ้นภายใต้โควตา runner
2. **ตัวเลขที่ต้องขยับ:** Runner time ต่อคลิป ลดจาก ~4 ชม. เหลือ $\le 1.5$ ชม. โดยที่ Long-form watch-hours ต่อคลิปต้องไม่ลดลง (ปัจจุบัน AVD แค่ 93s–10.5 นาที คลิปยาว 120 นาทีไม่มีผลต่อชั่วโมงที่ได้จริง)
3. **วัดผลพิสูจน์ว่าคิดผิด:** ภายใน 5 วัน ถ้า watch-hours ต่อวันของคลิปสั้นลงต่ำกว่า 0.2 ชม./คลิป (เทียบกับฐานเดิม 6.9 ชม. / 400 views = ~0.017 ชม./วิว) แสดงว่าคิดผิด
4. **เวลาทำงาน & คน:** 0.5 ชั่วโมง (แก้ตัวแปร target duration ใน build script), ไม่ต้องมีคนเฝ้าหน้าเบราว์เซอร์

---
*หมายเหตุ: ข้อมูล genx ไม่ถูกนำมาเป็น action เนื่องจากโจทย์เจาะจงแก้ปัญหา dharma นาทีที่ 2 และไม่มีข้อมูล retention curve รายนาทีของ genx*

## 2. Decision (ak)
- accepted #1 (First 120 s content lock) and #2 (opening must not be emptier than the body). Built as
  `scripts/first_2min_gate.py` and wired into `build_night.py` before the render (text) and at verify
  (voice), with `--allow-weak-opening` for a repair run of an already-approved piece.
- rejected #3 (cut compilations to 30-45 min): measured AVD is 93 s, so length is not what binds the
  hours, and the channel already gets 400 long-form views per 28 days against a daily cap of 3 uploads --
  supply is not the constraint. Runner time is a cost, not the goal; the 4-hour build is paid once.
- also rejected: gm's framing that dead air alone explains the cliff. Both gates now exist, so whichever
  of the two is the real cause will show up as a different number on the same 3 uploads.

## 3. Verify (must carry a measured number)
- measurement: (a) the gate itself -- `scripts/test_first_2min_gate.py`, both directions; (b) real
  content -- `first_2min_gate.py --title "ธรรมะก่อนนอน ปล่อยวางความเครียด" --script
  content/night_auto_202653_r234`; (c) the effect -- `analytics.retention_at(..., 120)` on the next 3
  dharma uploads, against the 25% base.
- result: gate 10/10 checks pass (refuses a subject named only after 120 s, a greeting opener, a 2 s hole
  inside the opening, an opening 10+ points emptier than its own body, and is BLIND on a missing track);
  the real night set passes; **the effect is NOT yet measured** -- no upload has run under the new gate,
  so 2-min retention is still 25% and the 40% target is unverified.
