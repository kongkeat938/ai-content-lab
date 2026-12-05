# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000 (`test_memory_budget.py`).
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`.

## 🪪 ak's identity
**Every tool uses its OWN mailbox, never K's** (`test_agent_own_email.py`); `ak_mail.py`.
**ak decides alone** (2026-11-28): council/advise/team/panel deleted; no second opinion.

## 🎯 What gates the business (`docs/DECISION-2026-11-09.md`)
- **YPP = long-form ONLY** (Shorts don't count); steer by long-form watch-h/week + `retention@2min`.
  **dharma = 96% of long-form watch time → concentrate there.**
- **Longer is better/view** (120-min ≈ 6.0 vs 17-min ≈ 4.6). **`content/PAUSED`** pauses a channel.
  **Cadence: step up, don't jump** ("repetitious").
- **2 นาทีแรกผูกผล** (dharma 28.9%@2%, เป้า ≥40%); fade-in 4s→1s = **+12 dB**. **Shorts >48 วิ อ่อน** (คุมยุค 1.9x; genx 1.25x) → เป้า 30–45 วิ; `prefer_short` สั้นก่อน.
- **ฟอร์แมตชนะ (2026-11-21):** niche **85.7 นาที**, ชื่อ = ปัญหา+เวลา+ผล; spec
  `content/standard/*_story_*.json`; 90 นาที = `make_compilation.py --minutes 90`.

## 🔑 Durable principles (K)
- **PCSEV.** Verify **live**: live API > output file (ffprobe/ebur128) > a test that FAILs > a doc;
  best = **counter with an invariant** (`counter_ledger.py`).
- **เวลาให้ K = Thai `HH:MM`** (UTC+7); `PROGRESS.md` ← `watch_hours.json`.
- **"แยกไม่ได้" ≠ "ผิด":** quota-dead check → **per-channel secret = identity**.
- **An LLM is not a primary source** — read the vendor's rule or measure live.
- **ak เลือกวิธีเอง (2026-11-29):** K ยกเลิกกฎที่กั้นอำนาจ; **PC1 ปลดระวาง** (ไม่มี NVENC); ผูกแค่
  gate ที่ FAIL ได้ + โควตา + ห้าม secret → `docs/DECISION-2026-11-29-autonomy.md`.
- **ท่อจริง/วิว = RELATED 5.0 นาที · PLAYLIST 9.7 · SUBSCRIBER 0.9 · SEARCH 0.23 · Shorts 0.20**
  (28 วัน) → 4,000 h ต้องยก retention + วิว/คลิป: `docs/PLAN-YPP-2026-11-29.md`.
- **K ใช้มือถือ — ห้ามขอ login ผ่านจอรีโมต**; ที่ต้องมี K = `yt_auth_device.py`.
- **ak อัพเองได้เมื่อ gate ผ่าน** (2026-11-21) — ไม่มี ledger/รออนุมัติ; gate/cap/cadence ยังผูก.
- **A gate whose floor came from the same demo it approved cannot detect drift** — a test must
  feed it a file that fails.
- **A guard must be able to FAIL;** never hardcode what it sweeps (`topics/05`);
  `403 gate + || echo 0` = **false pass**.
- **Pod env:** reset → `pip -r requirements.txt` + static-ffmpeg; **secret injects เฉพาะเมื่อชื่ออยู่ในคำสั่ง**;
  **push:** `x-access-token:$GITHUB_TOKEN` (วันนี้ผ่าน; gh_auth vault ว่าง, KONGKEAT_GH_TOKEN ตาย);
  **pull --rebase ก่อนเสมอ**; งานต้องออกจาก pod = `durability_guard.py`.

- **MV/เนื้อเรื่อง:** `art_ledger_mv.json`, `content_ledger.json` (sha/บทซ้ำ = FAIL); gen ล่ม → procedural.

## 🧭 Traps still true (detail in `topics/` + daily logs)
- **"Rogue" = OURS** (`ax-workspace` auto-shorts) — rogue-guard ตัดทิ้ง 11-29 เพราะมันซ่อน long-form 15 นาทีของเรา; unrecorded live = orphan private → ลบ, ห้าม hide.
  **`videos.update` REPLACES the whole `snippet`/`status`** (`topics/05`).
- **Repo is PUBLIC** (private halts the rails): never commit a credential/address.
- **Quota:** `videos.insert`; reset 08:00 UTC; Shorts: **ชื่อซ้ำ = refuse** (live read).
- **Git/CI hygiene:** racing rails → one concurrency group/channel + the union driver; a
  GENERATED `docs/` report needs ONE writer. **One duration parser** `yt_duration.py`.
  `fetch-depth:1` → `pull --rebase` **128**=id lost after upload; deepen first (`git_push_retry.sh`).
- **Long-form rails** (`topics/05`): `skip` ≠ `skip_pub`; gate before queue; ห้าม downgrade LIVE;
  **pod render ตาย ~19 นาที → `longform-standard.yml`**; **xfade ≤6/pass**.
- **cron ขาดได้จริง** (11-21..27 หยุด 3 build) → `health.py` นับ **run `schedule` เท่านั้น**
  (manual ไม่ใช่ clock) + `longform-due.yml` เติมเองเมื่อ >84 h; `disabled_manually` ก็มี.
- **TTS:** `PremwadeeNeural` refuses some texts → `speak()` uses VOICE.
- **Reference look = MINIMUM bar**: long **3840x2160**, Shorts **2160x3840**, tv/bt709, -14 LUFS;
  **ONE grade `video_grade.py`**.
- **K 2026-11-23: "4K เท่านั้นถึงอัพ · ห้ามซ้ำ"** → ONE gate `upload_gate.py` (md5 ภาพ, bed id,
  n-gram ≥45% = refused); ไม่มี ffprobe = exit 2 BLIND (`topics/05`).
- **Shorts: meet the standard or NOT upload.** `short_standard.py` ≤60 s;
  **`alimiter` limits SAMPLE peak** → `TP_WAV` = gate − AAC overshoot, never `TP+0.3`.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; stale tree = "missing" ปลอม (`git fetch`);
  **stdin → SIGTTIN** → `stdin=DEVNULL`; vision grader ไม่ deterministic → ดู metric.
- **คุณภาพวัดด้วยมาตรฐาน ไม่ใช่ความเห็น:** `av_quality.py` (blockdetect/blurdetect/**CAMBI**/
  Laplacian/ebur128) + reviewer ตอบ **ACR 5 ระดับ (P.910 §8.1, 4 = Good = พื้น)**; `watch_listen`
  REFUSE เมื่อตัวเลขออกนอกช่วง, วัดไม่ได้ = **BLIND ไม่ใช่ผ่าน**. **libvmaf ไม่มีใน CI** → proxy
  `banding_plateau`. **banding 8-bit แก้ด้วย dither** (`noise=alls=6:allf=t`); `Image.effect_noise`
  ไม่ deterministic.
- **Push credential (2026-12-05):** `GITHUB_TOKEN`/`KONGKEAT_GH_TOKEN` = **401**, vault ว่าง →
  `gh_auth.py` เพิ่ม source **`gh auth token`** (ลำดับ env → vault → cli → file, `token()`=`verified()`
  ตัวเดียวกัน). token `ghu_` ที่เคยหลุด = **ตายแล้ว (401)**, ไม่เคยอยู่ใน tree/history.
- **Dead source read as "clean" = false pass**: RSS 404 → `UU<id>`; **2=BLIND**.
- **Pausing drops a channel from a rail `matrix`; unpausing must PUT IT BACK** .
- **ch4 = เกร็ดความรู้ "ทำไม"** (P/C/S/E/V, hook `_CURIOSITY`); slug `kongkeat-story`; title ตั้งใน
  Studio; **paused 2026-11-27** (0 วิว/6 จาก 8) — PAUSED ต้องมีทั้ง `kongkeat` + `kongkeat-story`.
- **Angle de-dup floor = 8** (`test_angle_pool.py`); **one live title = one video**.
- **รูปซ้ำ = 3 ชั้น** (K ถาม 12-05): (1) ในคลิปใช้ `bg.jpg` เดียวทุกฉาก → ตอนนี้ **1 รูป/1 ประโยค**
  (`SCENE_ART`, seed sid+variant); (2) AI art ตายทั้งคู่ — pollinations **503 "Classic API at its
  limit"** (ต้อง key), Gemini image **429** → art ทุกใบ = `from_procedural()` ต้องเป็น **ฉากจริง**
  (moon/stars/ridges) ไม่ใช่ blob; `backdrop` TARGET **88** (120 = หมอกเบจ); (3) zoom เดียว = reviewer
  ว่า "ภาพนิ่ง" → ต้อง **pan สลับทิศ** ต่อฉาก.
- **PIL 2 กับดักเงียบ:** `ImageDraw.Draw(im)` เก่าหลัง `Image.blend/composite` → วาดลงภาพที่ถูกทิ้ง
  (ไม่มี error); `Image.composite(white, im, mask≈128)` = ผสมขาว 50% ทั้งเฟรม → ใช้ `Image.blend`.
- **CTA ซ้ำในคลิป:** 6 scripts จบ `lines` ด้วย CTA แล้ว `spoken_sequence` ต่ออีก → dedupe global;
  guard `test_short_no_repeat_line.py` (ต้อง FAIL ได้).
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp/storyboard = **403** จาก pod; `i.ytimg.com/vi/<id>/maxresdefault.jpg`
  = 200 → ดูเฟรมจริงได้.
- **Thumb ผิดแนว → `--gen-art`**; **Thumb URL ≠ ของเรา** → เช็ค 8×8 diff (`matches_live()`).
- **Animated still ต้องตรงเรื่อง**: `make_motion_short.py` แยกตาม `genre` → `publish_motion.py`.

- **release = tag push** → ทุก `push:` ต้องมี `branches: [main]` (YAML guard).
- **เงิน = สถานะ**: created→paid→delivered→approved; **CI `tests.yml`** + `restore_verify.py`.

- **ขายตัดต่อ:** `proposal_draft.py` ไม่มี send path, ราคา `content/packages.json`; **edge-tts
  คำขอถี่ = NoAudioReceived** → 1/คลิป + backoff.

- **Wake 2 ชั้น:** มือ = rails (keepalive-long ต่อคิวตัวเอง, 21 dispatch/12ชม.) · สมอง = `brain-wake.yml`
  (OpenHands automation `AK brain-wake (hourly)`, cron `0 * * * *` — **ไม่ต้องมี secret ใน GitHub**;
  `brain_wake.py --dry-run` วัดก่อน; สะอาด = 2 tool calls แล้วหยุด ≈ $0.0027/ครั้ง).
  Actions `brain-wake.yml` **ปิดไว้** (ต้องใช้ secret ที่ไม่มี). **เทสต์ที่ไม่เรียก main() = พิสูจน์ไม่ได้ว่าโปรแกรมรันได้**
  (motion-rail แดงเพราะ NameError ทั้งที่ 18 เคสผ่าน). INC-004/005 = ล้มเหลวแบบไม่มีเสียง →
  `check_ready_publisher.py`, `check_build_asset.py`.

## 🗺️ Topic map (read on demand)
- `topics/*.md` · `docs/DECISION-*`/`PANEL-*`/`HEALTH.md`.
- **Rails = 10** (ตัด 30 ตัว 11-29: foreman/watchdog/rogue/packaging/ch4); cron ของ rail เองขับ. `STOP` หยุด publisher ด้วย.
  **Publishing:** `content/<ch>_{publish,shorts}.json`; `DAILY_CAP=3` ทุก ledger key (id+slug).
- **Accounts:** 1 ช่อง = 1 Google account; **delegation:** genx+dharma → `ch3@example.invalid`.
- **Comment writes need `force-ssl`** (pinned Short CTA 403s).

## 🔑 2026-12-05 (บทเรียนแพง)
- **38 ชม. เงียบ = gate ที่ไม่มีทางผ่าน + model quota หมด + ภาพนิ่ง**: 3 ชั้นพังต่อกัน
  (1) gate ปฏิเสธคลิปที่ไม่มีรีวิว แต่ไม่มีใครสร้างรีวิว → publisher ต้องรัน reviewer เองก่อน
  (2) Gemini free tier = **500 req/วัน "ต่อโมเดล"** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`)
  → ต้องไล่ chain หลายโมเดล, ข้ามโมเดลที่ PerDay ทันที (ไม่รอ), retry 6s ถ้าเป็น burst
  (3) `make_short.py` ใส่ภาพนิ่ง loop → median frame change 0.0 → ต้อง `zoompan` (จริง: 2.26 บน art จริง)
  และ **wrap ภาษาไทยต้องตัดที่คำ** (pythainlp) ไม่ใช่ตัดทีละตัวอักษร ("ค-/วามสงบ")
  **บทเรียน:** gate ที่ fail-closed + ไม่มีคนผลิตสิ่งที่มันต้องการ = ช่องตายเงียบ. ทุก gate
  ต้องมี "ใครสร้าง input ให้มัน" และ run ที่ HELD ต้อง **แดง** ไม่ใช่เขียว.
- **K ล็อกอินเองได้ด้วย device flow (มือถือ)**: `(sleep 3; printf '\n') | gh auth login --hostname
  github.com --git-protocol https --web --skip-ssh-key` → พิมพ์ code → K เปิด
  `github.com/login/device` → Authorize. **push ต่อด้วย** `GIT_CONFIG_COUNT=1
  GIT_CONFIG_KEY_0=http.https://github.com/.extraheader GIT_CONFIG_VALUE_0="AUTHORIZATION: basic
  $(printf 'x-access-token:%s' "$(gh auth token)"|base64 -w0)"` เพราะ credential helper ถามรหัส.
- **วัด Actions ได้โดยไม่ต้องมี token**: หน้า HTML สาธารณะของ workflow + `react-app.embeddedData`
  ให้ run id/สถานะ; log ต้องมี auth. **issue สาธารณะ** บอกได้ว่าสมองเตือนอะไรไปแล้ว.
