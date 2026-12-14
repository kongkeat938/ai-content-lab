# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000 (`test_memory_budget.py`).
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`.

## 🪪 ak's identity
**Every tool uses its OWN mailbox, never K's** (`test_agent_own_email.py`); `ak_mail.py`.
**ak decides alone** (2026-11-28): council/advise/team/panel deleted; no second opinion.

## 🎯 What gates the business (`docs/DECISION-2026-11-09.md`)
- **YPP = long-form ONLY** (Shorts don't count); steer by long-form watch-h/week + `retention@2min`.
  **dharma = 96% ของ long-form watch time → ทุ่มที่นั่น.**
- **Longer is better/view**; **cadence: step up, don't jump**; `content/PAUSED` หยุดช่อง.
- **2 นาทีแรกผูกผล** (เป้า ≥40%); fade-in 4s→1s = +12 dB; **Shorts >48 วิ อ่อน** → 30–45 วิ.
- **ฟอร์แมตชนะ:** ชื่อ = ปัญหา+เวลา+ผล; 90 นาที = `make_compilation.py --minutes 90`.

## 🔎 The "rogue" uploader was ours
**`kongkeat938/ax-workspace` workflow `auto-shorts`** (same channels, same
`YT_CH*_REFRESH_TOKEN` secrets) — fixed with no human login. **Never** tell K to rotate the
GCP client secret: that kills our own rails (`test_rogue_truth.py` enforces this).

## 🔑 Durable principles (K)
- **PCSEV.** Verify **live**: live API > output file (ffprobe/ebur128) > test ที่ FAIL ได้ > doc;
  best = **counter with an invariant** (`counter_ledger.py`).
- **เวลาให้ K = Thai `HH:MM`** (UTC+7).
- **"แยกไม่ได้" ≠ "ผิด":** quota-dead check → per-channel secret = identity.
- **An LLM is not a primary source** — อ่านกฎผู้ให้บริการหรือวัดเอง.
- **ak เลือกวิธีเอง (11-29):** PC1 ปลดระวาง; ผูกแค่ gate ที่ FAIL ได้ + โควตา + ห้าม secret.
- **K ใช้มือถือ — ห้ามขอ login ผ่านจอรีโมต**; ที่ต้องมี K = `yt_auth_device.py`.
- **ak อัพเองได้เมื่อ gate ผ่าน** (11-21) — ไม่มี ledger/รออนุมัติ; gate/cap/cadence ยังผูก.
- **A guard must be able to FAIL;** ห้าม hardcode สิ่งที่มันควรกวาด (`topics/05`);
  `403 + || echo 0` = false pass; test ที่ import pytest = asserts nothing;
  **hum = เส้น** (strongest bin ±3 Hz ≥25%; pink noise เคยถูกหาว่า hum).
- **Pod:** reset → `pip -r requirements.txt` + static-ffmpeg; secret inject เมื่อชื่อในคำสั่ง;
  **pull --rebase ก่อนเสมอ**; ออก = `durability_guard.py`; **pod หายเงียบได้** → commit ก่อนรันยาว;
  งานหนัก (4K/suite) = Actions ไม่ใช่ pod.
- **MV/เนื้อเรื่อง:** `art_ledger_mv.json`, `content_ledger.json` (sha/บทซ้ำ = FAIL).

## 🧭 Traps still true (detail in `topics/` + daily logs)
- **"Rogue" = OURS**; unrecorded live = orphan private → ลบ, ห้าม hide.
  **`videos.update` REPLACES the whole `snippet`/`status`** (`topics/05`).
- **Repo is PUBLIC** (private halts the rails): never commit a credential/address.
- **Quota:** `videos.insert`; reset 08:00 UTC; Shorts ชื่อซ้ำ = refuse (live read).
- **Git/CI:** racing rails → one concurrency group/channel + union driver; GENERATED `docs/`
  report = ONE writer; **one duration parser** `yt_duration.py`; `fetch-depth:1` → `pull --rebase`
  **128** = id lost after upload; **release = tag push** → ทุก `push:` ต้องมี `branches: [main]`.
- **Long-form rails** (`topics/05`): `skip` ≠ `skip_pub`; gate before queue; ห้าม downgrade LIVE;
  **pod render ตาย ~19 นาที → `longform-standard.yml`**; **xfade ≤6/pass**;
  **encode timeline ครั้งเดียว (group ≤6 + `-c copy`), guard 2.6/cap 290**.
- **Gate floor ต้องไม่ขัด platform cap:** 1.8 GB/90 นาที = ≤2837 kbps; upscale ปฏิเสธที่ต้นทาง
  (`make_poster(require_native=True)`, `--min-width`); detail-ratio แยกภาพนุ่ม vs upscale ไม่ได้.
- **cron ขาดได้จริง** → `health.py` นับ run `schedule` เท่านั้น (manual ไม่ใช่ clock) +
  `longform-due.yml` เติมเมื่อ >84 h; `disabled_manually` ก็มี.
- **วัดคลิปด้วยเฟรมเดียว = ผลขึ้นกับเฟรม** (12-14: banding 16% ↔ 87% ห่างกัน 60 วิ) → median 5 จุด.
- **hold ที่ใช้ retry ครบต้องเกษียณเป็น `blocked`** (ไม่งั้น health เรียก DUE ทุกชั่วโมงตลอดกาล)
  + **หลักฐานรีวิวต้อง commit** (runner ทิ้ง JSON = รีเฟสไม่ได้).
- **TTS:** `PremwadeeNeural` refuses some texts → `speak()` uses VOICE; **edge-tts ถี่ = NoAudioReceived**.
- **ไทยบนจอ:** `drawtext` ไม่จัดสระ/วรรณยุกต์ → `.ass` + `subtitles`; `alimiter level=0`.
- **Reference look:** long 3840x2160, Shorts 2160x3840, tv/bt709, -14 LUFS; `video_grade.py`.
- **K 11-23: "4K เท่านั้นถึงอัพ · ห้ามซ้ำ"** → ONE gate `upload_gate.py` (md5 ภาพ, bed id,
  n-gram ≥45%); ไม่มี ffprobe = exit 2 BLIND.
- **Shorts: meet the standard or NOT upload**; `short_standard.py` ≤60 s; **`alimiter` limits
  SAMPLE peak** → `TP_WAV` = gate − AAC overshoot.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; stale tree = "missing" ปลอม (`git fetch`);
  **stdin → SIGTTIN** → `stdin=DEVNULL`; vision grader → ดู metric.
- **คุณภาพวัดด้วยมาตรฐาน:** `av_quality.py` + ACR 5 ระดับ (P.910); วัดไม่ได้ = BLIND.
- **Push credential:** env/vault ตาย (401) → `gh_auth.py`.
- **Dead source อ่านเป็น "สะอาด" = false pass**: RSS 404 → `UU<id>`; 2 = BLIND.
- **Pausing drops a channel from a rail `matrix`; unpausing must PUT IT BACK**.
- **ch4 = เกร็ดความรู้ "ทำไม"**; PAUSED ต้องมีทั้ง `kongkeat` + `kongkeat-story`.
- **Angle de-dup floor = 8**; **one live title = one video**.
- **รูปซ้ำ = 3 ชั้น:** 1 รูป/1 ประโยค (`SCENE_ART`); `from_procedural()` ต้องเป็นฉากจริง
  (`backdrop` 88); zoom เดียว = "ภาพนิ่ง" → pan สลับทิศ.
- **PIL 2 กับดักเงียบ:** `ImageDraw.Draw(im)` เก่าหลัง `blend/composite` → วาดลงภาพที่ถูกทิ้ง;
  `Image.composite(white, im, mask≈128)` = ผสมขาว 50% → ใช้ `Image.blend`.
- **CTA ซ้ำ:** 6 scripts จบด้วย CTA แล้ว `spoken_sequence` ต่ออีก → dedupe; `test_short_no_repeat_line.py`.
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp/storyboard = 403 จาก pod; `i.ytimg.com/vi/<id>/maxresdefault.jpg` = 200.
- **Thumb ผิดแนว → `--gen-art`**; **URL ≠ ของเรา** → 8×8 diff (`matches_live()`).
- **เงิน = สถานะ** created→paid→delivered→approved; **CI `tests.yml`**.
- **Wake 2 ชั้น:** มือ = rails · สมอง = OpenHands `AK brain-wake (hourly)`;
  **เทสต์ที่ไม่เรียก main() = พิสูจน์ไม่ได้ว่าโปรแกรมรันได้**.

## 🗺️ Topic map (read on demand)
- `topics/*.md` · `docs/DECISION-*`/`HEALTH.md`.
- **Rails = 10**; switch หยุด publisher = **`content/STOP`**.
  **Publishing:** `content/<ch>_{publish,shorts}.json`; `DAILY_CAP=3` ต่อ ledger key.
- **Accounts:** 1 ช่อง = 1 Google account; genx+dharma → `ch3@example.invalid`; comment writes need `force-ssl`.
