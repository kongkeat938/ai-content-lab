# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000 (`test_memory_budget.py`).
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`. PCSEV = ch4 rail.

## 🎯 Business (`docs/DECISION-2026-11-09.md`, `PLAN-YPP-2026-11-29.md`)
- **YPP = long-form ONLY** (Shorts don't count). dharma = most long-form hours → concentrate there.
- **Pace 2026-12-15:** long-form 76.5 h/28 d = 2.7 h/day; 4,000 h needs **11 h/day = 4.0x**.
  Views/clip ≈ 3.5/day × ~6 min (dharma) ⇒ **~30 live long-forms = target**; supply, not length, is the lever.
- **Distribution collapsed 12-05→12-14** (dharma views/day 6,137→329→492; Shorts ~1,000→0).
  YouTube tests ~1,000 impressions then stops; near-duplicate TTS volume correlates with **0 views**.
  **Do not scale repetitive volume**; raise variety, keep cadence 1 long-form/day/channel.
- **2 นาทีแรกผูกผล** (dharma 25%@2 min, เป้า ≥40%); fade-in 4s→1s = +12 dB. Shorts >48 s อ่อน → 30–45 s.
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
- **cron ขาดได้จริง** → `rail-due`/`longform_due` backfill from each workflow's own cron; a failed fire
  retries after its grace, so a *gate that cannot pass* is what starves a rail (2026-12-05).
  **Repair grace must expire BEFORE the morning read** (measured 12-28: watch-hours grace 240 ⇒ repair
  due 10:17Z, audit read 10:16Z ⇒ blind morning); read jobs (timeout ≤15) capped at 120.
- **Alerts must close themselves:** `alert_issue.py --close` on success, `brain_wake.close_issues()`
  on a clean check, or 30 issues sit open and the alarm goes unreadable.
- **TTS:** `PremwadeeNeural` refuses some texts → `speak()` uses VOICE; edge-tts คำขอถี่ = NoAudioReceived.
- **ไทยบนจอ:** `drawtext` ไม่จัดสระ → `.ass` + `subtitles`; `alimiter level=0`; it limits SAMPLE peak.
- **Look:** long 3840x2160, Shorts 2160x3840, tv/bt709, −14 LUFS (`video_grade.py`, `av_quality.py`).
- **4K เท่านั้นถึงอัพ · ห้ามซ้ำ** → `upload_gate.py` (md5, bed id, n-gram ≥45%); no ffprobe = exit 2 BLIND.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; **stdin → SIGTTIN** → `stdin=DEVNULL`.
- **`SystemExit("3: msg")` = exit 1** → a refusal must raise `REFUSED_EXIT_CODE=3`; a refusal that
  records nothing makes the selector hand back the SAME clip every run (10 red pcsev-short runs 12-29).
- **Mural Shorts are stills** → reviewer REFUSE 1/5 "ภาพนิ่งค้าง"; motion must come from the long-form.
- **คิว af_longform ต้องมี ≥2 สเปก** (`MIN_QUEUE`); คิว 1 = แห้งทันทีหลัง build ตัวถัดไป (12-22,23,27,28).
- **PIL 2 กับดักเงียบ:** stale `ImageDraw` after `blend/composite`; use `Image.blend`, not `composite`.
- **รูปซ้ำ 3 ชั้น:** 1 รูป/1 ประโยค (`SCENE_ART`); AI art ตาย → procedural scene, `backdrop` TARGET 88; pan สลับทิศ.
- **CTA ซ้ำ:** dedupe `spoken_sequence` (`test_short_no_repeat_line.py`).
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp = 403 จาก pod → `i.ytimg.com/vi/<id>/maxresdefault.jpg`.
- **Wake 2 ชั้น:** rails = มือ, OpenHands automation `AK brain-wake (hourly)` = สมอง (`brain_wake.py`).
  **เทสต์ที่ไม่เรียก main() = พิสูจน์ไม่ได้ว่าโปรแกรมรันได้.**

## 🗺️ Map
- `topics/*.md` · `docs/DECISION-*` · `docs/HEALTH.md` · `docs/watch_hours.json` (the YPP counter).
- **Rails = 10**; ledgers `content/<ch>_{publish,shorts}.json`, `DAILY_CAP=3` per key (id+slug union).
- **Accounts:** 1 ช่อง = 1 Google account; genx+dharma delegate to `ch3@example.invalid`.


## 🪪 ak's identity
**Every tool uses its OWN mailbox, never K's** (`test_agent_own_email.py`); `ak_mail.py`.
**ak decides alone** (2026-11-28): council/advise/team/panel deleted; no second opinion.

## 🗂️ Second copy moved out (2026-12-28)
- The older full map (traps on PIL, CTA dedupe, thumb match, wake layers, money state,
  sales, topic map, the 2026-12-05 lesson) now lives in `topics/11-memory-index-2026-12-28.md`.
  Read it on demand; the index keeps one line per invariant only.
