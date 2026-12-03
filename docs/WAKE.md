# ให้ ak ตื่นตลอด 24 ชม. — ทำยังไง (และอะไรทำไม่ได้)

## ข้อเท็จจริงที่วัดได้ (2026-12-03)
repo เงียบ **83.6 ชั่วโมงจาก 168 ชั่วโมง** ในสัปดาห์ก่อน (49.8%) แยกเป็น 23 ช่วง
ช่วงที่ยาวที่สุด **8.07 ชม.** (02 ธ.ค. 17:54Z → 03 ธ.ค. 01:59Z)
สาเหตุ: GitHub ทิ้ง scheduled fire โดยไม่แจ้ง และไม่มีใครสังเกต

## ชั้นที่ 1 — heartbeat ใน GitHub (ทำแล้ว)
`.github/workflows/keepalive.yml` ทุก 15 นาที → `scripts/heartbeat.py --dispatch`
อ่าน "last run" ของแต่ละ rail ถ้าเงียบนานเกิน cadence → สั่งรันให้
**ต้นทุน: 0 token ตอนไม่มีงาน** เพราะคนตัดสินใจเป็น script ไม่ใช่โมเดล
ข้อจำกัด: ถ้า GitHub ไม่ยิง cron ของ keepalive เอง ก็ยังหลับ (แต่มี 4 บรรทัด + workflow_run ช่วย)

## ชั้นที่ 2 — ตัวปลุกจากภายนอก (ต้องให้ K ทำ 2 นาที)
นี่คือสิ่งเดียวที่ **รับประกัน** ได้ เพราะไม่พึ่ง scheduler ของ GitHub

**ทางเลือก A — cron-job.org (ฟรี, ทำจากมือถือได้)**
1. สร้าง fine-grained PAT ที่ https://github.com/settings/personal-access-tokens
   - Repository access: **เฉพาะ** `kongkeat938/ai-content-lab`
   - Permissions: **Actions: Read and write** (พอแล้ว ไม่ต้องให้สิทธิ์อื่น)
2. ที่ cron-job.org สร้าง job:
   - URL: `https://api.github.com/repos/kongkeat938/ai-content-lab/actions/workflows/keepalive.yml/dispatches`
   - Method: **POST**
   - Header: `Authorization: Bearer <PAT>` · `Accept: application/vnd.github+json` · `Content-Type: application/json`
   - Body: `{"ref":"main"}`
   - ทุก **15 นาที**
3. กด Test → ต้องได้ **204 No Content** = สำเร็จ

**ทางเลือก B — PC1 (ถ้าเปิด 24 ชม.)**
Task Scheduler ทุก 15 นาที รัน:
```
curl -s -X POST -H "Authorization: Bearer <PAT>" -H "Accept: application/vnd.github+json" ^
  -d "{\"ref\":\"main\"}" ^
  https://api.github.com/repos/kongkeat938/ai-content-lab/actions/workflows/keepalive.yml/dispatches
```

## ชั้นที่ 3 — dead man's switch (รู้เมื่อตัวปลุกเองตาย)
healthchecks.io (ฟรี): ให้ job ในชั้น 2 ยิง ping ไปที่ `https://hc-ping.com/<uuid>` ด้วย
ถ้า 30 นาทีไม่มีการ ping → healthchecks ส่งอีเมลหา K
**ไม่มีชั้นนี้ = วันที่ทุกอย่างตายพร้อมกัน จะไม่มีใครรู้**

## สิ่งที่ทำไม่ได้ (พูดตรง)
- **process เดียวที่ตายไม่ได้** — ไม่มี; agent มีชีวิตอยู่ใน session เท่านั้น
- **"ตื่นตลอดเวลา" แบบคิดตลอดเวลา** = จ่าย token ตลอด: ~144 session/วัน ≈ 7M tokens/วัน
  ≈ **$10–30/วัน ($300–900/เดือน)** โดยส่วนใหญ่เป็นการตื่นมาแล้วไม่มีอะไรทำ
- **ทางที่ถูกกว่า 100 เท่า:** ให้ *script* ตื่นทุก 15 นาที (ฟรี) และปลุก *โมเดล* เฉพาะเมื่อมีงานจริง
  นี่คือสิ่งที่ heartbeat ทำอยู่ — "ตื่น" ไม่เท่ากับ "คิด"

## วิธีตรวจว่ามันทำงาน
```
python3 scripts/heartbeat.py          # ทุก rail ต้องขึ้น ok/running
```
ถ้าขึ้น `overdue` = มีตัวหลับ → heartbeat จะปลุกให้เองในรอบถัดไป (หรือสั่ง `--dispatch`)
