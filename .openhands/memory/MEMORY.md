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
- **2 นาทีแรกผูกผล** (dharma 28.9%@2%, เป้า ≥40%); fade-in 4s→1s = **+12 dB**. **Shorts >48 วิ อ่อน**
  → เป้า 30–45 วิ; `prefer_short` สั้นก่อน.
- **ฟอร์แมตชนะ:** niche 85.7 นาที, ชื่อ = ปัญหา+เวลา+ผล; `content/standard/*_story_*.json`;
  90 นาที = `make_compilation.py --minutes 90`.

## 🔑 Durable principles (K)
- **PCSEV.** Verify **live**: live API > output file (ffprobe/ebur128) > a test that FAILs > a doc;
  best = **counter with an invariant** (`counter_ledger.py`).
- **เวลาให้ K = Thai `HH:MM`** (UTC+7); `PROGRESS.md` ← `watch_hours.json`.
- **"แยกไม่ได้" ≠ "ผิด":** quota-dead check → **per-channel secret = identity**.
- **An LLM is not a primary source** — read the vendor's rule or measure live. **4K audio `-vn`;
  freeze floor 0.02 ≠ 0.5.**
- **ak เลือกวิธีเอง (11-29):** K ยกเลิกกฎที่กั้นอำนาจ; **PC1 ปลดระวาง** (ไม่มี NVENC); ผูกแค่
  gate ที่ FAIL ได้ + โควตา + ห้าม secret → `docs/DECISION-2026-11-29-autonomy.md`.
- **ท่อจริง/วิว = RELATED 5.0 นาที · PLAYLIST 9.7 · SUBSCRIBER 0.9 · SEARCH 0.23 · Shorts 0.20**
  (28 วัน) → 4,000 h ต้องยก retention + วิว/คลิป: `docs/PLAN-YPP-2026-11-29.md`.
- **K ใช้มือถือ — ห้ามขอ login ผ่านจอรีโมต**; ที่ต้องมี K = `yt_auth_device.py`.
- **ak อัพเองได้เมื่อ gate ผ่าน** (2026-11-21) — ไม่มี ledger/รออนุมัติ; gate/cap/cadence ยังผูก.
- **A gate whose floor came from the same demo it approved cannot detect drift** — a test must
  feed it a file that fails.
- **A guard must be able to FAIL;** never hardcode what it sweeps (`topics/05`);
  `403 gate + || echo 0` = **false pass**; test ที่ import pytest = **asserts nothing** เมื่อรันเป็นไฟล์;
  **hum = เส้น** (strongest bin ±3 Hz ≥25% ของ band; pink noise เคยถูกหาว่า hum).
- **Pod:** reset → `pip -r requirements.txt` + static-ffmpeg; secret injects เมื่อชื่ออยู่ในคำสั่ง;
  push = `x-access-token:$GITHUB_TOKEN`; **pull --rebase ก่อนเสมอ**; ออกจาก pod = `durability_guard.py`.

- **MV/เนื้อเรื่อง:** `art_ledger_mv.json`, `content_ledger.json` (sha/บทซ้ำ = FAIL); gen ล่ม → procedural.

## 🧭 Traps still true (detail in `topics/` + daily logs)
- **"Rogue" = OURS** (`ax-workspace` auto-shorts); unrecorded live = orphan private → ลบ, ห้าม hide.
  **`videos.update` REPLACES the whole `snippet`/`status`** (`topics/05`).
- **Repo is PUBLIC** (private halts the rails): never commit a credential/address.
- **Quota:** `videos.insert`; reset 08:00 UTC; Shorts: **ชื่อซ้ำ = refuse** (live read).
- **Git/CI hygiene:** racing rails → one concurrency group/channel + the union driver; a
  GENERATED `docs/` report needs ONE writer. **One duration parser** `yt_duration.py`.
  `fetch-depth:1` → `pull --rebase` **128**=id lost after upload; deepen first (`git_push_retry.sh`).
- **Long-form rails** (`topics/05`): `skip` ≠ `skip_pub`; gate before queue; ห้าม downgrade LIVE;
  **pod render ตาย ~19 นาที → `longform-standard.yml`**; **xfade ≤6/pass**;
  **4K medium 0.44x → encode timeline ครั้งเดียว (group ≤6 + `-c copy`), guard 2.6/cap 290**.
- **Gate floor ต้องไม่ขัด platform cap:** 1.8 GB/90 นาที = ≤2837 kbps ⇒ floor 2900 ปฏิเสธทุก
  long build (12-12 เสีย 3.5 ชม.); **upscale ปฏิเสธที่ต้นทาง** `make_poster(require_native=True)`,
  art `gen_cover_image --min-width`; detail-ratio แยกภาพนุ่มจริง vs upscale ไม่ได้ (`topics/05`).
- **cron ขาดได้จริง** (11-21..27 หยุด 3 build) → `health.py` นับ **run `schedule` เท่านั้น**
  (manual ไม่ใช่ clock) + `longform-due.yml` เติมเองเมื่อ >84 h; `disabled_manually` ก็มี.
- **TTS:** `PremwadeeNeural` refuses some texts → `speak()` uses VOICE.
- **ไทยบนจอ:** `drawtext` ไม่จัดสระ/วรรณยุกต์ → `.ass` + `subtitles`; `alimiter level=0` (`topics/07`).
- **Reference look:** long 3840x2160, Shorts 2160x3840, tv/bt709, -14 LUFS; `video_grade.py`.
- **K 2026-11-23: "4K เท่านั้นถึงอัพ · ห้ามซ้ำ"** → ONE gate `upload_gate.py` (md5 ภาพ, bed id,
  n-gram ≥45% = refused); ไม่มี ffprobe = exit 2 BLIND (`topics/05`).
- **Shorts: meet the standard or NOT upload.** `short_standard.py` ≤60 s;
  **`alimiter` limits SAMPLE peak** → `TP_WAV` = gate − AAC overshoot, never `TP+0.3`.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; stale tree = "missing" ปลอม (`git fetch`);
  **stdin → SIGTTIN** → `stdin=DEVNULL`; vision grader → ดู metric.
- **คุณภาพวัดด้วยมาตรฐาน:** `av_quality.py` + ACR 5 ระดับ (P.910); วัดไม่ได้ = BLIND (`topics/07`).
- **Push credential:** env/vault ตาย (401) → `gh_auth.py` ใช้ `gh auth token` ด้วย.
- **Dead source read as "clean" = false pass**: RSS 404 → `UU<id>`; 2=BLIND.
- **Pausing drops a channel from a rail `matrix`; unpausing must PUT IT BACK** .
- **ch4 = เกร็ดความรู้ "ทำไม"** (P/C/S/E/V, hook `_CURIOSITY`); slug `kongkeat-story`; title ตั้งใน
  Studio; **paused 2026-11-27** (0 วิว/6 จาก 8) — PAUSED ต้องมีทั้ง `kongkeat` + `kongkeat-story`.
- **คลิปซ้ำ = โครงภาพ ไม่ใช่ md5:** `from_procedural` 8 ฉากตาม prompt + `phash` ledger
  (`upload_gate`, ≤64/256 = refuse); ปิด dharma 148 + genx 153 (2026-12-13).
- **Angle de-dup floor = 8** (`test_angle_pool.py`); **one live title = one video**.
- **รูปซ้ำ = 3 ชั้น:** (1) `bg.jpg` เดียวทุกฉาก → **1 รูป/1 ประโยค** (`SCENE_ART`);
  (2) AI art ตาย (pollinations 503, Gemini 429) → `from_procedural()` ต้องเป็น **ฉากจริง**,
  `backdrop` TARGET **88**; (3) zoom เดียว = "ภาพนิ่ง" → **pan สลับทิศ**.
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
- **Rails = 10** (ตัด 30 ตัว 11-29: foreman/watchdog/rogue/packaging/ch4); cron ของ rail เองขับ. switch หยุด publisher = **`content/STOP`** (root `STOP` ตายแล้ว).
  **Publishing:** `content/<ch>_{publish,shorts}.json`; `DAILY_CAP=3` ทุก ledger key (id+slug).
- **Accounts:** 1 ช่อง = 1 Google account; **delegation:** genx+dharma → `ch3@example.invalid`.
- **Comment writes need `force-ssl`** (pinned Short CTA 403s).

## 🔑 2026-12-05 (บทเรียนแพง → `topics/05`)
**38 ชม. เงียบ = gate ที่ไม่มีทางผ่าน + model quota หมด + ภาพนิ่ง** (3 ชั้นพังต่อกัน).
บทเรียน: gate fail-closed ที่ไม่มีใครผลิต input ให้ = ช่องตายเงียบ; run ที่ HELD ต้อง **แดง**.
K ล็อกอินเองได้ด้วย device flow (มือถือ); วัด Actions จาก HTML สาธารณะได้โดยไม่ต้องมี token.

## 🔑 2026-12-13 (Shorts เงียบ 2.5 วัน)
- **disable ด้วยมือ ≠ paused:** `heartbeat.py` มี `DISABLED_OK` (ว่าง) → disable ที่ไม่อยู่ในลิสต์ = fault.
- **run รอ concurrency = `pending`** ไม่ใช่ `queued`; นับ `status != completed` เป็น busy ไม่งั้น dispatch ทับ → GitHub ยกเลิก pending → วน.
- `build_chapter_plan` รับ procedural card ได้ทุก style (ฉาก 4K จริง) — test เดิมล้าสมัย.
- `mux_guarded()` วัด TP หลัง mux แล้วลด ceiling ตาม AAC overshoot; gate 40–60 วิผ่าน.

- **Thumb 9:16 = `short_{sid}.jpg`** (build จาก art/shot สะอาด): อย่าสร้างจาก frame
  ที่มี caption → hook ซ้ำ 2 ชั้น; live Short cover อ่านที่ `shortsAspectRatio`/`sardefault`
  ไม่ใช่ `maxres` (16:9 auto frame) — 205 `zKX2DB71ENw`, 235 `r_369YvzPms` แก้แล้ว.
