# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000 (`test_memory_budget.py`).
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`.

## 🎯 Business (`docs/DECISION-2026-11-09.md`, `PLAN-YPP-2026-11-29.md`)
- **YPP = long-form ONLY** (Shorts don't count). dharma = most long-form hours → concentrate there.
- **Pace 2026-12-15:** 2.7 h/day; 4,000 h needs **11 h/day (4.0x)** ⇒ **~30 live long-forms = target**
  (3.5 views/day × ~6 min); supply, not length, is the lever.
- **Distribution collapsed 12-05→12-14** (6,137→329→492/day).
- **2 นาทีแรกผูกผล** (dharma 25%@2 min, เป้า ≥40%); fade-in 4s→1s = +12 dB. Shorts 30–45 s.
- **Cadence: step up, don't jump**; **`content/PAUSED`**/`content/STOP` = switch.

## 📺 Channels
- **PCSEV** = AF's channel (`kongkeat938/ai-content-lab`, `content/OWNERS.json`); genx/dharma = ak's. `pcsev-af.yml` = 1 mural story/run จาก `content/af_longform/<ep>/spec.json`.

## 🔑 Principles (K)
- Verify **live**: live API > real output file > a test that can FAIL > a doc. Best = counter with an invariant.
- **An LLM is not a primary source.** **A guard must be able to FAIL**; never hardcode what it sweeps.
- **Time to K = Thai `HH:MM`** (UTC+7). K is on a phone → only `yt_auth_device.py`, never noVNC.
- **ak decides and publishes alone** (2026-11-21/29): gates + cap + YouTube rules still bind.
- **Pod:** `pip -r requirements.txt` + `static-ffmpeg`; **commit before long runs**; heavy renders = Actions.

## 🧭 Traps still true (detail in `topics/`, esp. `05-durable-traps.md`)
- **`${ secrets.X }` (มีช่องว่าง) = literal** → step BLIND; guard `test_workflow_yaml.py`.
- **The cap must count the union of channel-id and slug ledger keys**, and **one upload = one stamp**
  even when two clocks write it (rail time + `publishedAt`, ~1 min apart): `_ledger_keys()`,
  `sync_upload_log.DEDUPE_MINUTES`.
- **A refusal must advise from the projection it refused on**, never a second probe
  (`fits_minutes()`, 2026-12-14: "95 min refused, 96 min advised").
- **Unreadable = BLIND, not zero:** feed 503 → Data API fallback → exit 2 (`af_hourly_watch.py`).
- **"Rogue" = OURS** (`ax-workspace` auto-shorts); unrecorded live = orphan private → ลบ. **`videos.update` REPLACES snippet/status.**
- **Repo is PUBLIC** (private halts rails): never commit a credential/address.
- **`af_upload.py` เลือก token ตาม channel id** (`analytics.CHANNELS`): เคย hardcode CH4 → ch1 ตายที่ด่านเอง.
- **description มี `<`/`>` = 400 invalidDescription** → `clean_description()` (`test_description_clean.py`).
- **Quota:** `videos.insert`, reset 08:00 UTC; **1 live title = 1 video**; ชื่อซ้ำ = refuse.
  quota = **ต่อบัญชี**: 403 ช่องเดียวห้ามหยุดทั้ง run; reserve 3,400 ให้ publish; ledger = floor.
  **Publish ก่อน upkeep เสมอ** (12-24: upkeep กิน quota 08:05/08:20 → ช่องเงียบ 24 ชม.;
  slots 09:30/13:30/17:30, upkeep 20:05/21:20; guard `test_quota_order.py`).
  **exit 2 = deferral ไม่ใช่แดง** (403 ที่หายเอง 08:00) → ไม่งั้น rail-due ยิงซ้ำทุก 45 นาที.
  **403 quotaExceeded ใกล้เพดาน = ไม่แน่นอน** (วัด 6/10 สำเร็จ) → retry ด้วย backoff
  (`ai_label.call`); 403 ครั้งเดียวไม่ใช่หลักฐานว่าโควต้าหมด.
- **AI disclosure = `containsSyntheticMedia`** (write-only — `videos.list` ไม่คืน) → `ai_label.py`
  + ledger `content/ai_labels.json`; 50 units/คลิป. **ทุก status write ต้องส่ง flag**
  (update ทับทั้งก้อน = label หาย; `test_ai_label_on_upload.py`).
- **Gate floor ต้องไม่ขัด platform cap** (1.8 GB/90 min ⇒ ≤2837 kbps) — 2900 ปฏิเสธทุก build;
  upscale ปฏิเสธที่ต้นทาง (`make_poster(require_native=True)`).
- **Long-form rails** (`topics/05`): `skip` ≠ `skip_pub`; xfade ≤6/pass; one encode pass then `-c copy`;
  4K medium 0.44x. Size: CRF ladder 20–30, one projection for the whole timeline.
- **cron ขาดได้จริง** → `rail-due` เติมจาก cron ของแต่ละ workflow; gate ที่ผ่านไม่ได้ = rail ตายเงียบ.
- **Alerts must close themselves** (`alert_issue.py --close`) or 30 open issues hide the alarm.
- **TTS: เสียงชายเท่านั้น** (K 2026-12-19) — `th-TH-NiwatNeural` (F0 142 Hz vs หญิง 193 Hz);
  Gemini male-list; **`gtts` ตัดออก** (หญิง) → `NARRATOR=gtts` = raise; probe เปลี่ยน *จังหวะ*;
  guard `test_male_voice_only.py`.
- **ไทยบนจอ:** `drawtext` ไม่จัดสระ → `.ass` + `subtitles`; `alimiter level=0`; it limits SAMPLE peak.
- **Look:** long 3840x2160, Shorts 2160x3840, tv/bt709, −14 LUFS (`video_grade.py`, `av_quality.py`).
- **4K เท่านั้นถึงอัพ · ห้ามซ้ำ** → `upload_gate.py` (md5, bed id, n-gram ≥45%); no ffprobe = exit 2 BLIND.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; **stdin → SIGTTIN** → `stdin=DEVNULL`.
- **PIL 2 กับดักเงียบ:** stale `ImageDraw` after `blend/composite`; use `Image.blend`, not `composite`.
- **รูปซ้ำ 3 ชั้น:** 1 รูป/1 ประโยค (`SCENE_ART`); AI art ตาย → procedural scene, `backdrop` TARGET 88; pan สลับทิศ.
- **CTA ซ้ำ:** dedupe `spoken_sequence` (`test_short_no_repeat_line.py`).
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp = 403 จาก pod → `i.ytimg.com/vi/<id>/maxresdefault.jpg`.
- **Comment writes need `force-ssl`** → the pinned Short CTA 403s on every upload (needs K's re-consent).
- **Wake 2 ชั้น:** rails = มือ, `AK brain-wake (hourly)` = สมอง **เทสต์ที่ไม่เรียก main() = ไม่พิสูจน์.**
- **apt ช้า → 124 = rail ตาย** → install retry + `Acquire::http::Timeout`; **`exit 0` จบ step ไม่จบ job**
  → กัน loop ด้วย **guard job + `needs`**, cap 3/ชม. ที่ rail-due.

- **YPP = long-form 365 วัน + subs net** (`counter_ledger.ypp_one`; ยอดทั้งช่องปน Shorts = เกินจริง 7×).
  12-27: genx 35.1 h / dharma 125.8 h จาก 4,000 (4%); subs 463/1,000. **คอขวด = วิว long-form**
  (7–26 วิว/คลิป, AVD ~3 นาที) ไม่ใช่จำนวนคลิป; คิวลึก 10 วัน → `QUEUE_MAX_DAYS=7` (`longform_due`).
  **upload ≠ release**: นับ `publishAt` ไม่ใช่ `publishedAt`. `docs/YPP-DISTANCE-2026-12-27.md`.

## 🗺️ Map
- `topics/*.md` · `docs/DECISION-*` · `docs/HEALTH.md` · `docs/watch_hours.json`.
- **Long-form = ความยาว narration** (12-24: 8 pieces ≈250 คำ → ไฟล์ 703 วิ = 21 คำ/นาที,
  ที่เหลือเป็น bed; audio gate ห้าม bed > 2× narration → `pieces=20` วน arc คือทางไป 40+ นาที;
  guard `test_gen_night_stages.py`).
- **Rails = 10**; ledgers `content/<ch>_{publish,shorts}.json`, `DAILY_CAP=3` per key (id+slug union).
- **Accounts:** 1 ช่อง = 1 Google account; genx+dharma delegate to `ch3@example.invalid`.

## 🎥 Generative video → `topics/06`
- **`gen_video_ai.py` = text-to-video จริง** (HF Space `Lightricks/ltx-video-distilled`, ฟรี ไม่มี account):
  720x1280 (max side 1280, ≤8.5 s/ช็อต) → join + bed −14 LUFS; **frozen shot = REFUSE** (`MOTION_FLOOR`).
- **ZeroGPU quota ต่อ IP ~3 calls** (3 s = 120 s GPU, 8 s = 150 s) → `--from-shots` ต่อจากที่เซฟไว้;
  `--slow 2 --size 1080x1920` = 14.3 วิ จาก 3 ช็อต (motion จริง ไม่ใช่ภาพนิ่ง); **720x1280 ไม่ใช่ 4K master**.
