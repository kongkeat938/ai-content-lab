# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000 (`test_memory_budget.py`).
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`.

## 🎯 Business (`docs/DECISION-2026-11-09.md`, `PLAN-YPP-2026-11-29.md`)
- **YPP = long-form ONLY** (Shorts don't count). dharma = most long-form hours → concentrate there.
- **Pace 2026-12-15:** long-form 76.5 h/28 d = 2.7 h/day; 4,000 h needs **11 h/day = 4.0x**.
  Views/clip ≈ 3.5/day × ~6 min ⇒ **~30 live long-forms = target**; supply, not length, is the lever.
- **Distribution collapsed 12-05→12-14** (dharma views/day 6,137→329→492; Shorts ~1,000→0).
  YouTube tests ~1,000 impressions then stops; near-duplicate TTS = **0 views**.
  **Do not scale repetitive volume**; keep 1 long-form/day/channel.
- **2 นาทีแรกผูกผล** (dharma 25%@2 min, เป้า ≥40%); fade-in 4s→1s = +12 dB. Shorts >48 s อ่อน → 30–45 s.
- **Cadence: step up, don't jump** ("repetitious"). **`content/PAUSED`** / `content/STOP` = switch.

## 🔑 Principles (K)
- **PCSEV**: P→C→S→E→**V**. Verify **live**: live API > real output file > a test that can FAIL > a doc.
  Best = a **counter with an invariant**.
- **An LLM is not a primary source.** **A guard must FAIL**; never hardcode what it sweeps.
- **Time to K = Thai `HH:MM`** (UTC+7). K on a phone → `yt_auth_device.py`, never noVNC.
- **ak decides and publishes alone** (2026-11-21/29): gates + cap + YouTube rules still bind.
- **Pod:** `pip -r requirements.txt` + `static-ffmpeg`; **commit before long runs**; heavy = Actions.

## 🧭 Traps still true (detail in `topics/`, esp. `05-durable-traps.md`)
- **A one-brace expression is literal:** `GH_TOKEN: ${ secrets.X }` never substituted → step BLIND,
  `|| true` hid it for 3 days (2026-12-15). Guard `test_workflow_yaml.py`.
- **The cap must count the union of channel-id and slug ledger keys**, and **one upload = one stamp**
  even when two clocks write it (rail time + `publishedAt`, ~1 min apart): `_ledger_keys()`,
  `sync_upload_log.DEDUPE_MINUTES`.
- **A refusal must advise from the projection it refused on**, never a second probe
  (`fits_minutes()`, 2026-12-14: "95 min refused, 96 min advised").
- **Unreadable = BLIND, not zero:** feed 503 → Data API fallback → exit 2 (`af_hourly_watch.py`).
- **"Rogue" = OURS** (`ax-workspace` auto-shorts); unrecorded live = orphan private → ลบ. **`videos.update` REPLACES snippet/status.**
- **Repo is PUBLIC** (private halts rails): never commit a credential/address.
- **Quota:** `videos.insert`, reset 08:00 UTC; **one live title = one video**; ชื่อซ้ำ = refuse.
- **`published` ≠ live:** id ที่ช่องไม่มี = `DEAD ID` (`publish_batch` rc=1, guard
  `test_publish_dead_id.py`); 12-15 g139 = 90 นาทีไม่เคยขึ้น.
- **Cover ซ้ำ = วัด "ภาพ" ไม่ใช่ตัวหนังสือ:** ตัดแถบ 9:16 กลางออกจาก canvas (maxres ของ Short =
  เฟรมวิดีโอ + ปกแปะกลาง), median 9px, 32x32 cosine ≥0.95 = ภาพเดียว, luma <45 = มืด
  (`cover_measure.py`); `thumbnails.set` = **50 quota/ใบ** → `covers-daily.yml`.
- **Gate floor ต้องไม่ขัด platform cap** (1.8 GB/90 min ⇒ ≤2837 kbps): 2900 refused every long build.
  **Upscale ปฏิเสธที่ต้นทาง** (`make_poster(require_native=True)`, `gen_cover_image --min-width`).
- **Long-form rails** (`topics/05`): `skip` ≠ `skip_pub`; xfade ≤6/pass; one encode pass then `-c copy`;
  4K medium 0.44x. Size: CRF ladder 20–30, one projection for the whole timeline.
- **`content/STOP` ต้องมี `until=`** (ยกเลิกเองได้) — stop ไม่มีวันจบ = ช่องเงียบ 38 ชม. (12-05);
  ทุก uploader ต้อง `require_running` (guard `test_kill_switch.py` sweep จาก workflow).
- **cron ขาดได้จริง** → `rail-due`/`longform_due` backfill from each workflow's own cron; a failed fire
  retries after its grace, so a *gate that cannot pass* is what starves a rail (2026-12-05).
- **Alerts must close themselves:** `alert_issue.py --close` on success, `brain_wake.close_issues()`
  on a clean check, or 30 issues sit open and the alarm goes unreadable.
- **TTS:** `PremwadeeNeural` refuses some texts → `speak()` uses VOICE; edge-tts คำขอถี่ = NoAudioReceived.
- **ไทยบนจอ:** `drawtext` ไม่จัดสระ → `.ass` + `subtitles`; `alimiter level=0`; it limits SAMPLE peak.
- **Look:** long 3840x2160, Shorts 2160x3840, tv/bt709, −14 LUFS (`video_grade.py`, `av_quality.py`).
- **4K เท่านั้นถึงอัพ · ห้ามซ้ำ** → `upload_gate.py` (md5, bed id, n-gram ≥45%); no ffprobe = exit 2 BLIND.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; **stdin → SIGTTIN** → `stdin=DEVNULL`.
- **PIL 2 กับดักเงียบ:** stale `ImageDraw` after `blend/composite`; use `Image.blend`, not `composite`.
- **รูปซ้ำ 3 ชั้น:** 1 รูป/1 ประโยค (`SCENE_ART`); AI art ตาย → procedural scene, `backdrop` TARGET 88; pan สลับทิศ.
- **หนึ่งชื่อ = หนึ่งคลิปจริง ๆ** (`unique_title` ทำ unique แค่ *เลขฉบับ* → 5 long-form
  ชื่อเดียวกัน 76/80 ตัว วิว 186→71→101→88→9); ชื่อกลาง = บรรทัดเปิดของชุด (`distinct_title`),
  ปกพิมพ์แค่ hook ≤34 ตัว + `ensure_legible` luma ≥45; **wake ต้องมี counter ธุรกิจ**
  (`business`: ชม. long-form 28 วัน vs median 2..14 วัน) ไม่งั้นสัปดาห์ที่ร่วง 9% ยัง ALL GREEN.
- **Retention คือประตูจริง (12-15):** 9 long-form 77-82% ออกจากคลิปก่อน 2% (คลิป 90 นาที = ~2 นาที)
  เหลือหาง 3-9% อยู่เป็นชั่วโมง; watch-hour มาจาก **RELATED_VIDEO 3.4-4.0 นาที/วิว**
  → `retention_check.py`, `docs/RETENTION-2026-12-15.md`.
- **CTA ซ้ำ:** dedupe `spoken_sequence` (`test_short_no_repeat_line.py`).
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp = 403 จาก pod → `i.ytimg.com/vi/<id>/maxresdefault.jpg`.
- **Comment writes ต้อง `force-ssl`** → pinned CTA 403 ทุกครั้ง (รอ K).
- **Wake 2 ชั้น:** rails = มือ (keepalive-long) · `brain-wake.yml` = สมอง (hourly, ไม่ต้องมี secret);
  **เทสต์ที่ไม่เรียก main() = พิสูจน์ไม่ได้ว่ารันได้**.
## 🗺️ Map

- `topics/*.md` · `docs/DECISION-*` · `docs/HEALTH.md` · `docs/watch_hours.json` (the YPP counter).
- **Rails = 11** (covers-daily 12-15); ledgers `content/<ch>_{publish,shorts}.json`, `DAILY_CAP=3` per key (id+slug union).
- **Accounts:** 1 ช่อง = 1 Google account; genx+dharma delegate to `ch3@example.invalid`.
