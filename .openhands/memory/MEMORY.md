# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · budget 6,000 (`test_memory_budget.py`).
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`.

## 🎯 Business
- **YPP = long-form ONLY** (Shorts don't count); dharma = 96% of long-form watch time → concentrate there.
- **Pace 2026-12-15:** 76.5 h/28 d = 2.7 h/day; 4,000 h needs **11 h/day = 4.0x**.
  Views/clip ≈ 3.5/day × ~6 min ⇒ **~30 live long-forms**; supply, not length, is the lever.
- **Distribution collapsed 12-05→12-14** (dharma views/day 6,137→329→492; Shorts ~1,000→0).
  Near-duplicate TTS volume correlates with **0 views** → raise variety, cadence 1 long-form/day.
- **2 นาทีแรกผูกผล** (dharma 25-29%@2 min, เป้า ≥40%); fade-in 4s→1s = **+12 dB**; Shorts >48 s อ่อน → 30–45 s.
- **ท่อจริง/วิว:** RELATED 5.0 นาที · PLAYLIST 9.7 · SUBSCRIBER 0.9 · SEARCH 0.23 (28 วัน).
- **Cadence: step up, don't jump.** **`content/PAUSED`** / **`content/STOP`** = switch.

## 🔑 Principles (K)
- Verify **live**: live API > output file (ffprobe/ebur128) > a test that can FAIL > a doc. Best = counter + invariant.
- **An LLM is not a primary source**; read the vendor's rule or measure. **A guard must FAIL**; never hardcode what it sweeps.
- **เวลาให้ K = Thai `HH:MM`** (UTC+7). K อยู่มือถือ → `yt_auth_device.py`, ห้าม noVNC.
- **ak decides, builds, publishes alone** (11-21/28/29); PC1 retired. Gates + cap + YouTube rules still bind.
- **Pod:** `pip -r requirements.txt` + static-ffmpeg; commit before long runs; heavy renders = Actions; pod หายกลางงานได้.

## 🧭 Traps still true (detail `topics/05`, `07`)
- **One-brace `${{ secrets.X }}` → literal** → step BLIND, `|| true` hid it 3 days (`test_workflow_yaml.py`).
- **Cap counts the union of id+slug keys**; one upload = one stamp (`_ledger_keys()`, `DEDUPE_MINUTES`).
- **A refusal must advise from the projection it refused on** (`fits_minutes()`).
- **Unreadable = BLIND, not zero** (503 → fallback → exit 2); dead RSS 404 → `UU<id>`.
- **"Rogue" = OURS**; unrecorded live = orphan private → ลบ. **`videos.update` REPLACES snippet/status.**
- **Repo is PUBLIC**; **Quota** `videos.insert` reset 08:00 UTC; **one live title = one video**.
- **Gate floor ต้องไม่ขัด platform cap** (1.8 GB/90 min ⇒ ≤2837 kbps); **upscale ปฏิเสธที่ต้นทาง**.
- **Long-form rails:** `skip` ≠ `skip_pub`; xfade ≤6/pass; one encode pass + `-c copy`; 4K medium 0.44x;
  pod render ตาย ~19 min → `longform-standard.yml`.
- **cron ขาดได้จริง** → due-backfill; **gate ที่ผ่านไม่ได้ = ช่องตายเงียบ** (12-05, 38 h); **alerts must close themselves**.
- **TTS** `PremwadeeNeural` refuses some texts; edge-tts ถี่ = NoAudioReceived.
- **ไทยบนจอ** → `.ass` + `subtitles`; `alimiter level=0` limits SAMPLE peak → `TP_WAV` = gate − AAC overshoot.
- **Look:** long 3840x2160, Shorts 2160x3840, tv/bt709, −14 LUFS (`video_grade.py`, `av_quality.py`, ACR P.910).
- **4K เท่านั้นถึงอัพ · ห้ามซ้ำ** → `upload_gate.py`; no ffprobe = exit 2 BLIND.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; **stdin → SIGTTIN** → `stdin=DEVNULL`; `fetch-depth:1` → `pull --rebase` 128.
- **PIL:** stale `ImageDraw` after blend/composite (no error); use `Image.blend`.
- **รูปซ้ำ 3 ชั้น:** 1 รูป/1 ประโยค; AI art ตาย → procedural scene (`backdrop` 88); zoom เดียว = ภาพนิ่ง → pan สลับทิศ.
- **CTA ซ้ำ** → dedupe `spoken_sequence` (`test_short_no_repeat_line.py`).
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp 403 จาก pod → `i.ytimg.com/vi/<id>/maxresdefault.jpg`; thumb → 8×8 diff.
- **Comment writes need `force-ssl`** (pinned Short CTA 403s).
- **Wake 2 ชั้น:** rails = มือ · `AK brain-wake (hourly)` = สมอง; **เทสต์ที่ไม่เรียก main() พิสูจน์ไม่ได้ว่าโปรแกรมรันได้**.
- **ch4 paused** (0 วิว/6 จาก 8); PAUSED ต้องมีทั้ง `kongkeat` + `kongkeat-story`; **matrix: unpause ต้องใส่กลับ**.
- **Angle de-dup floor 8** (`test_angle_pool.py`); **release = tag push** → `branches: [main]`.

## 🔑 2026-12-16 (บทเรียนแพง → `topics/05`)
**คลิปยาว = บทพูด 10-16 นาที วน 5-9 รอบ** (receipt `cycles`); AVD 88-774 วิ ไม่ถึงรอบเดียว ⇒ วนไม่ซื้อชั่วโมงดู
แต่กิน runner 7.7x และเข้าข่าย "template" ของนโยบาย. แก้แล้ว: `sequence_to_length()` = 1 รอบ, `mix` `duration=longest`,
`--minutes 0` = ความยาวตามบท, guard `test_no_repeat_narration.py` + `title_truth.py` (ชื่อต้องตรงความยาวจริง).
**เพดานจริง:** bed ยาวกว่าคำพูด ~5x → master -14 LUFS ชน TP -3.3 dBFS ⇒ เป้า 60-90 นาทีใช้ไม่ได้.

## 🗺️ Map
- `topics/*.md` · `docs/DECISION-*` · `docs/HEALTH.md` · `docs/watch_hours.json` (YPP counter).
- **Rails = 10**; ledgers `content/<ch>_{publish,shorts}.json`; `DAILY_CAP=3` per key (id+slug union).
- **Accounts:** 1 ช่อง = 1 Google account; genx+dharma delegate → `ch3@example.invalid`.
- **ak มี mailbox เอง** (`ak_mail.py`, `test_agent_own_email.py`).
