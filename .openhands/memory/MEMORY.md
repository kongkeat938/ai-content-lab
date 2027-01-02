# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000 (`test_memory_budget.py`).
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`. PCSEV = ch4 rail.

## 🎯 Business (`docs/DECISION-2026-11-09.md`, `PLAN-YPP-2026-11-29.md`)
- **YPP = long-form ONLY** (Shorts don't count). dharma = most long-form hours → concentrate there.
- **Pace 12-28:** 128.6 h/90 d = 85.7 นาที/วัน; 4,000 h = **660 นาที/วัน (7.7x)**. คนหลุดที่ **นาที 1–2**
  (retention −61..83 pts ทุกคลิป) ⇒ ไม่ใช่จำนวนคลิปหรือความยาว — แก้ที่สองนาทีแรก (`topics/13`).
- **Distribution collapsed 12-05→12-14** (dharma 6,137→329 views/day): YouTube tests ~1,000
  impressions then stops; near-duplicate TTS volume = **0 views**. ไม่สเกลปริมาณซ้ำ; cadence 1/วัน/ช่อง.
- fade-in 4s→1s = +12 dB; Shorts >48 s อ่อน → 30–45 s.
- **Cadence: step up, don't jump** ("repetitious"). **`content/PAUSED`** / `content/STOP` = switch.

## 🔑 Principles (K)
- Verify **live**: live API > real output file > a test that can FAIL > a doc. Best = a counter with an invariant.
- **An LLM is not a primary source.** **A guard must be able to FAIL**; never hardcode what it sweeps.
- **Time to K = Thai `HH:MM`** (UTC+7). K is on a phone → only `yt_auth_device.py`, never noVNC.
- **ak decides and publishes alone** (2026-11-21/29): gates + cap + YouTube rules still bind.
- **Pod:** `pip -r requirements.txt` + `static-ffmpeg`; **commit before long runs**; heavy renders = Actions.

## 🧭 Traps still true (detail in `topics/`, esp. `05-durable-traps.md`)
- **A one-brace expression is literal:** `GH_TOKEN: ${ secrets.X }` never substituted → step BLIND,
  `|| true` hid it for 3 days (2026-12-15). Guard `test_workflow_yaml.py`.
- **The cap must count the union of channel-id and slug ledger keys**, and **one upload = one stamp**
  even when two clocks write it (rail time + `publishedAt`, ~1 min apart): `_ledger_keys()`,
  `sync_upload_log.DEDUPE_MINUTES`.
- **A refusal must advise from the projection it refused on**, never a second probe
  (`fits_minutes()`, 2026-12-14: "95 min refused, 96 min advised").
- **Unreadable = BLIND, not zero:** feed 503 → Data API fallback → exit 2 (`af_hourly_watch.py`).
- **"Rogue" = OURS** (`ax-workspace` `auto-shorts`); unrecorded live = orphan private → ลบ. **`videos.update` REPLACES snippet/status.**
- **Repo is PUBLIC** (private halts rails): never commit a credential/address.
- **Quota:** `videos.insert`, reset 08:00 UTC; **one live title = one video**; ชื่อซ้ำ = refuse.
- **Gate floor ต้องไม่ขัด platform cap** (1.8 GB/90 min ⇒ ≤2837 kbps): 2900 refused every long build.
  **Upscale ปฏิเสธที่ต้นทาง** (`make_poster(require_native=True)`, `gen_cover_image --min-width`).
- **Long-form rails** (`topics/05`): `skip` ≠ `skip_pub`; xfade ≤6/pass; one encode pass then `-c copy`;
  4K medium 0.44x. Size: CRF ladder 20–30, one projection for the whole timeline.
- **cron ขาดได้จริง** → `rail-due`/`longform_due` backfill from each workflow's own cron (**รวม `counter-ledger` 12-29**); a failed fire
  retries after its grace, so a *gate that cannot pass* is what starves a rail (2026-12-05).
  **Repair grace must expire BEFORE the morning read** (measured 12-28: watch-hours grace 240 ⇒ repair
  due 10:17Z, audit read 10:16Z ⇒ blind morning); read jobs (timeout ≤15) capped at 120.
- **Alerts must close themselves:** `alert_issue.py --close` on success, `brain_wake.close_issues()`
  on a clean check, or 30 issues sit open and the alarm goes unreadable.
- **2 นาทีแรกตัดสิน AVD:** retention หลุด 61–83 pts @1–2 นาที; ต้นเหตุ = วลี/บรรทัด +
  edge-tts 1.1 วิ/newline ⇒ 66% เสียง; แก้ `flow_lines()` + `PART_TAIL` 0.5 (`topics/13`).
- **TTS:** `PremwadeeNeural` refuses some texts → `speak()` uses VOICE; edge-tts คำขอถี่ = NoAudioReceived.
- **ไทยบนจอ:** `drawtext` ไม่จัดสระ → `.ass` + `subtitles`; `alimiter level=0`; it limits SAMPLE peak.
- **Look:** long 3840x2160, Shorts 2160x3840, tv/bt709, −14 LUFS (`video_grade.py`, `av_quality.py`).
- **4K เท่านั้นถึงอัพ · ห้ามซ้ำ** → `upload_gate.py` (md5, bed id, n-gram ≥45%); no ffprobe = exit 2 BLIND.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; **stdin → SIGTTIN** → `stdin=DEVNULL`.
- **ขอบเขตงาน = 2 ช่องเท่านั้น: dharma + genx** (K 2026-12-29 อีกครั้ง: "ทำแค่ 2 ช่อง ไม่ต้องไปยุ่ง pcsev").
  PCSEV/ch4 = AF (`content/OWNERS.json`) — ห้าม build/อัพ/ตัด Short/แก้ rail ของ ch4 แม้จะเห็นมันแดง.
- **`SystemExit("3: msg")` = exit 1** (ไม่ใช่ 3) — บทเรียน 2026-12-29; ใช้ `REFUSED_EXIT_CODE` เมื่อต้องส่งรหัสจริง.
- **PIL 2 กับดักเงียบ:** stale `ImageDraw` after `blend/composite`; use `Image.blend`, not `composite`.
- **รูปซ้ำ 3 ชั้น:** 1 รูป/1 ประโยค (`SCENE_ART`); AI art ตาย → procedural scene, `backdrop` TARGET 88; pan สลับทิศ.
- **CTA ซ้ำ:** dedupe `spoken_sequence` (`test_short_no_repeat_line.py`).
- **Hook/เมตา 1 ด่าน (2026-12-29):** `af_metadata_and_hook_guard.py` ก่อน TTS + ก่อน upload; hook genx
  หมุน 5 แบบตาม `episode_index % 5` (`hook_shapes.py`), แบน "คุณมีสิทธิ์/ไม่ต้อง/อนุญาต"; dharma ห้าม
  คำสั่งกายภาพใน 60 วิแรก (ผ่อนคลายท้ายคลิป); นาทีในชื่อ = ffprobe เท่านั้น; ลิงก์ข้ามช่อง = refuse.
- **`scripts/progress.py` บัง `progress` ของ static_ffmpeg** → หา ffmpeg/ffprobe ด้วย glob
  `site-packages/static_ffmpeg/bin/*/`; **"ลงท้ายด้วยวรรณยุกต์" ไม่ใช่คำตัด** ("อยู่","ได้" ผ่าน).
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp = 403 จาก pod → `i.ytimg.com/vi/<id>/maxresdefault.jpg`.
- **Wake 2 ชั้น:** rails = มือ, OpenHands automation `AK brain-wake (hourly)` = สมอง (`brain_wake.py`).
  **เทสต์ที่ไม่เรียก main() = พิสูจน์ไม่ได้ว่าโปรแกรมรันได้.**

## 🗺️ Map
- `topics/*.md` · `docs/DECISION-*` · `docs/HEALTH.md` · `docs/watch_hours.json` (the YPP counter).
- **Rails = 10**; ledgers `content/<ch>_{publish,shorts}.json`, `DAILY_CAP=3` per key (id+slug union).
- **Accounts:** 1 ช่อง = 1 Google account; genx+dharma delegate to `ch3@example.invalid`.


## 🚧 ขอบเขต (K, 2026-12-29)
**ch4 / PCSEV ไม่ใช่ของ ak — ห้ามแตะ** (ห้ามแก้โค้ด, ห้ามทดสอบ, ห้ามรายงานสถานะช่องนั้น).
ak รับผิดชอบแค่ **genx (ch1)** และ **dharma (ch2)**. ของ ch4 อยู่ในมือ AF.

## 🪪 ak's identity
**Every tool uses its OWN mailbox, never K's** (`test_agent_own_email.py`); `ak_mail.py`.
**ak decides alone** (2026-11-28): council/advise/team/panel deleted; no second opinion.
**gm = standing advisor on every job** (2027-01-02, `scripts/gm.py`): open with `gm.py task "<job>"` →
`agent/tasks/` plan → fill decision + a **numbered** result (`task_problems()` refuses otherwise);
`gemini-3.5-flash` + `thinkingBudget 0`, `DAILY_CAP 24` then BLIND; gm proposes, a gate decides.

## 🗂️ Second copy moved out
Old full map (PIL, CTA dedupe, thumb, wake, money) → `topics/11-memory-index-2026-12-28.md`.
