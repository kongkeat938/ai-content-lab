# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000.
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`.

## 🪪 ak's identity
**Every tool uses its OWN mailbox, never K's** (`test_agent_own_email.py`); `ak_mail.py`.
**ak decides alone** (2026-11-28): council/advise/team/panel deleted; no second opinion.
**พันธกิจ (K 2026-12-06): ช่วยคนพ้นทุกข์ ให้กำลังใจ** — `docs/MISSION.md`; ทุกคลิปต้องให้อะไรที่ใช้ได้คืนนั้น.

## 🎯 What gates the business (`docs/DECISION-2026-11-09.md`)
- **YPP = long-form ONLY** (Shorts don't count); steer by long-form watch-h/week + `retention@2min`.
  **dharma = 96% ของ watch time long-form → เน้นที่นี่.**
- **Longer is better/view** (120 นาที ≈ 6.0 vs 17 นาที ≈ 4.6). **`content/PAUSED`** pauses a channel.
  **Cadence: step up, don't jump.**
- **2 นาทีแรกผูกผล** (dharma 28.9%@2%, เป้า ≥40%); fade-in 4s→1s = **+12 dB**; **Shorts >48 วิ อ่อน** → เป้า 30–45 วิ.
- **ฟอร์แมตชนะ (2026-11-21):** niche **85.7 นาที**, ชื่อ = ปัญหา+เวลา+ผล; spec `content/standard/*_story_*.json`;
  90 นาที = `make_compilation.py --minutes 90`.

## 🔑 Durable principles (K)
- **PCSEV.** Verify **live**: live API > output file (ffprobe/ebur128) > a test that FAILs > a doc; best = **counter with an invariant** (`counter_ledger.py`).
- **เวลาให้ K = Thai `HH:MM`** (UTC+7); `PROGRESS.md` ← `watch_hours.json`.
- **"แยกไม่ได้" ≠ "ผิด":** quota-dead check → **per-channel secret = identity**.
- **An LLM is not a primary source** — read the vendor's rule or measure live. **4K audio `-vn`; freeze floor 0.02 ≠ 0.5.**
- **ak เลือกวิธีเอง (11-29):** PC1 ปลดระวาง; ผูกแค่ gate ที่ FAIL ได้ + โควตา + ห้าม secret → `docs/DECISION-2026-11-29-autonomy.md`.
- **ท่อจริง/วิว = RELATED 5.0 นาที · PLAYLIST 9.7 · SUBSCRIBER 0.9 · SEARCH 0.23 · Shorts 0.20** (28 วัน) → `docs/PLAN-YPP-2026-11-29.md`.
- **K ใช้มือถือ — ห้ามขอ login ผ่านจอรีโมต**; ที่ต้องมี K = `yt_auth_device.py`.
- **ak อัพเองได้เมื่อ gate ผ่าน** (2026-11-21) — gate/cap/cadence ยังผูก.
- **A gate built from the demo it approved cannot detect drift** — feed it a failing file.
- **A guard must be able to FAIL;** never hardcode what it sweeps (`topics/05`); `403 gate + || echo 0` = **false pass**.
- **Pod env:** reset → `pip -r requirements.txt` + static-ffmpeg; **secret injects เฉพาะเมื่อชื่ออยู่ในคำสั่ง**;
  **push:** `x-access-token:$GITHUB_TOKEN` (gh_auth vault ว่าง); **pull --rebase ก่อนเสมอ**.
- **MV/เนื้อเรื่อง:** `art_ledger_mv.json`, `content_ledger.json` (sha/บทซ้ำ = FAIL); gen ล่ม → procedural.

## 🧭 Traps still true — full list in `topics/05-durable-traps.md`
- **"4K" วัดที่ bitrate ไม่ใช่ขนาด** — การ์ด 1080p ขยาย 2x = ไม่มี 2160p (native ≈3.3 Mbps, upscale ≈2.4).
  **เกตใหม่ต้องแก้ fixture ของเทสต์ด้วย** ไม่งั้น rail หยุดที่ขั้น test.
- **spec → คลิป 8 นาที ≠ 90 นาที** ; 90 นาที = `make_compilation`.
- **คลิปที่ YouTube จะปล่อยเองแต่ไม่มี manifest = ของนอก** → `orphan_scheduled.py` (ลบ ห้าม hide).
- **"Rogue" = OURS** (`ax-workspace` auto-shorts); unrecorded live = orphan private → ลบ, ห้าม hide.
  **`videos.update` REPLACES the whole `snippet`/`status`**.
- **Repo is PUBLIC**: never commit a credential/address. **Quota:** `videos.insert`, reset 08:00 UTC; Shorts ชื่อซ้ำ = refuse.
- **Long-form rails:** `skip` ≠ `skip_pub`; ห้าม downgrade LIVE; **pod render ตาย ~19 นาที → `longform-standard.yml`**; **xfade ≤6/pass**.
- **cron ขาดได้จริง** → `health.py` นับ run `schedule` เท่านั้น + `longform-due.yml` เติมเองเมื่อ >84 h.
- **Reference look = MINIMUM bar**: long **3840x2160**, Shorts **2160x3840**, tv/bt709, -14 LUFS; **ONE grade `video_grade.py`**.
- **K 2026-11-23: "4K เท่านั้นถึงอัพ · ห้ามซ้ำ"** → ONE gate `upload_gate.py` (md5 ภาพ, bed id, n-gram ≥45%); ไม่มี ffprobe = exit 2 BLIND.
- **Shorts: meet the standard or NOT upload.** `short_standard.py` ≤60 s; **`alimiter` limits SAMPLE peak** → `TP_WAV` = gate − AAC overshoot.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; **stdin → SIGTTIN** → `stdin=DEVNULL`; vision grader ไม่ deterministic → ดู metric.
- **คุณภาพวัดด้วยมาตรฐาน:** `av_quality.py` + reviewer **ACR 5 ระดับ (P.910, 4=พื้น)**; วัดไม่ได้ = BLIND; banding → dither (`topics/07`).
- **Dead source read as "clean" = false pass**: RSS 404 → `UU<id>`; **2=BLIND**.
- **Pausing drops a channel from a rail `matrix`; unpause must PUT IT BACK.**
- **ch4 = เกร็ดความรู้ "ทำไม"**; slug `kongkeat-story`; **paused 2026-11-27** — PAUSED ต้องมีทั้ง `kongkeat` + `kongkeat-story`.
- **Angle de-dup floor = 8** (`test_angle_pool.py`); **one live title = one video**.
- **รูปซ้ำ = 3 ชั้น:** 1 รูป/1 ประโยค (`SCENE_ART`); AI art ตาย → `from_procedural()` ฉากจริง, `backdrop` TARGET **88**;
  zoom เดียว → **pan สลับทิศ**. long-form ยังการ์ดนิ่ง (`make_chapter_video`).
- **PIL 2 กับดักเงียบ:** `ImageDraw.Draw(im)` เก่าหลัง `Image.blend` → วาดลงภาพที่ถูกทิ้ง;
  `Image.composite(white,im,mask≈128)` = ขาว 50% ทั้งเฟรม → ใช้ `Image.blend`.
- **CTA ซ้ำในคลิป:** dedupe global; guard `test_short_no_repeat_line.py`.
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp = 403 จาก pod; `i.ytimg.com/vi/<id>/maxresdefault.jpg` = 200.
- **Thumb:** ผิดแนว → `--gen-art`; URL ≠ ของเรา → 8×8 diff (`matches_live()`).
- **Animated still ต้องตรงเรื่อง**: `make_motion_short.py` แยกตาม `genre` → `publish_motion.py`.
- **release = tag push** → ทุก `push:` ต้องมี `branches: [main]`. **เงิน/ขายตัดต่อ/edge-tts** → `topics/05-durable-traps.md`.
- **Wake 2 ชั้น:** มือ = rails · สมอง = `brain-wake.yml` (cron `0 * * * *`); `brain_wake.py --dry-run` วัดก่อน.
  **เทสต์ที่ไม่เรียก main() = พิสูจน์ไม่ได้ว่าโปรแกรมรันได้**.

## 🗺️ Topic map (read on demand)
- `topics/*.md` · `docs/DECISION-*`/`HEALTH.md` · **2026-12-05 lessons:** `topics/2026-12-05-lessons.md`.
- **Rails = 10** (ตัด 30 ตัว 11-29); `STOP` หยุด publisher. **Publishing:** `content/<ch>_{publish,shorts}.json`; `DAILY_CAP=3`.
- **Accounts:** 1 ช่อง = 1 Google account; **delegation:** genx+dharma → `ch3@example.invalid`.
- **Comment writes need `force-ssl`**.
