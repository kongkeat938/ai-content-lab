# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000 (`test_memory_budget.py`).
**`yt938-2`: read `docs/PROJECT-MAP.md` first**; detail in `topics/`.

## 🎯 Business (`docs/PLAN-YPP-2026-11-29.md`)
- **YPP = long-form ONLY** (Shorts don't count). dharma = most long-form hours → concentrate there.
- **Pace 2026-12-15:** 76.5 h/28 d = 2.7 h/day; 4,000 h needs **11 h/day = 4.0x**.
  Views/clip ≈ 3.5/day × ~6 min ⇒ **~30 live long-forms**; supply, not length, is the lever.
- **Distribution collapsed 12-05→12-14** (dharma views/day 6,137→329→492; Shorts ~1,000→0).
  YouTube tests ~1,000 impressions then stops; near-duplicate TTS volume correlates with **0 views**.
  **Do not scale repetitive volume**; raise variety, keep 1 long-form/day/channel.
- **2 นาทีแรกผูกผล** (dharma 25%@2 min, เป้า ≥40%); fade-in 4s→1s = +12 dB; Shorts >48 s อ่อน → 30–45 s.
- **Longer is better/view** (120 min ≈ 6.0 vs 17 min ≈ 4.6). **Cadence: step up, don't jump.**

## 🔑 Principles (K)
- **PCSEV** for every problem shown to K: Problem · Cause (measured) · Solution · Execute (done)
  · Verify (live). An incomplete PCSEV stated honestly beats a finished-looking claim.
- Verify **live**: live API > output file (ffprobe/ebur128) > a test that can FAIL > a doc;
  best = **counter with an invariant** (`counter_ledger.py`). **An LLM is not a primary source.**
- **A guard must be able to FAIL**; never hardcode what it sweeps. A gate whose floor came from the
  demo it approved cannot detect drift — feed it a file that fails.
- **Time to K = Thai `HH:MM`** (UTC+7). K is on a phone → `yt_auth_device.py`, never noVNC.
- **ak decides and publishes alone** (2026-11-21/29); PC1 retired. Gates + cap + YouTube rules bind.
- **Pod:** `pip -r requirements.txt` + `static-ffmpeg`; a secret injects only when its name appears
  in the command; **commit before long runs**; heavy renders = Actions; exit = `durability_guard.py`.

## 🧭 Traps still true (detail `topics/05-durable-traps.md`, `topics/10`)
- **One-brace expression is literal:** `GH_TOKEN: ${ secrets.X }` → step BLIND, `|| true` hid it 3 days.
- **The cap counts the union of id+slug keys**; one upload = one stamp (`DEDUPE_MINUTES`).
- **A refusal must advise from the projection it refused on** (`fits_minutes()`).
- **Unreadable = BLIND, not zero** (exit 2). A dead source read as "clean" = false pass.
- **"Rogue" = OURS** (`ax-workspace` auto-shorts); unrecorded live = orphan private → ลบ. `videos.update` REPLACES snippet/status.
- **Repo is PUBLIC** → never commit a credential/address. **Quota:** `videos.insert`, reset 08:00 UTC.
- **Gate floor ต้องไม่ขัด platform cap** (1.8 GB/90 min ⇒ ≤2837 kbps); **upscale ปฏิเสธที่ต้นทาง**.
- **Long-form rails:** `skip` ≠ `skip_pub`; xfade ≤6/pass; one encode pass then `-c copy`;
  **the picture must cover the audio** (`fill_to_audio`, 2026-12-17) or `-shortest` cuts the file
  back to the narration and the loudness gate fails.
- **cron ขาดได้จริง** → `rail-due` backfills from each workflow's own cron; a gate that cannot
  pass is what starves a rail (2026-12-05: 38 h silent).
- **Git:** `pull --rebase` before push; `git_push_retry.sh` (fetch-depth 1 → 128); ONE writer for a
  generated `docs/` report; every `push:` needs `branches: [main]`; one duration parser `yt_duration.py`.
- **Pausing a channel drops it from a rail `matrix`; unpausing must PUT IT BACK.**
- **TTS:** `PremwadeeNeural` refuses some texts; edge-tts คำขอถี่ = NoAudioReceived.
- **ไทยบนจอ:** `drawtext` ไม่จัดสระ → `.ass` + `subtitles`; `alimiter` limits SAMPLE peak
  (`TP_WAV` = gate − AAC overshoot).
- **Look:** long 3840x2160, Shorts 2160x3840, tv/bt709, −14 LUFS; `av_quality.py`, ACR 5 ระดับ.
- **4K เท่านั้นถึงอัพ · ห้ามซ้ำ** → `upload_gate.py`; no ffprobe = exit 2 BLIND. `short_standard.py` ≤60 s.
- **rail ตายตอน IMPORT** → `test_workflow_deps.py`; **stdin → SIGTTIN** → `stdin=DEVNULL`.
- **PIL:** stale `ImageDraw` after `blend/composite`; use `Image.blend`.
- **รูปซ้ำ 3 ชั้น:** 1 รูป/1 ประโยค; AI art ตาย → procedural scene; pan สลับทิศ.
- **Thumb ผิดแนว → `--gen-art`**; Thumb URL ≠ ของเรา → 8×8 diff.
- **ตรวจคลิปที่อัพแล้ว:** yt-dlp = 403 จาก pod → `i.ytimg.com/vi/<id>/maxresdefault.jpg`.
- **Comment writes need `force-ssl`** (pinned Short CTA 403s).
- **An alert must close itself** (`alert_issue.py --close`) or 30 issues go unread.

## 🗺️ Map
- `topics/*.md` · `docs/DECISION-*` · `docs/HEALTH.md` · `docs/watch_hours.json` (the YPP counter).
- **Rails = 10**; `content/<ch>_{publish,shorts}.json`, `DAILY_CAP=3` (id+slug union); stop = `content/STOP`.
- **Accounts:** 1 ช่อง = 1 Google account; genx+dharma delegate to `ch3@example.invalid`.
- **ch4** = เกร็ดความรู้ "ทำไม" (slug `kongkeat-story`), paused 2026-11-27 — PAUSED needs both slugs.
- **MV:** `art_ledger_mv.json`, `content_ledger.json` (sha/บทซ้ำ = FAIL); gen ล่ม → procedural.

## 🪪 ak
Own mailbox, never K's (`ak_mail.py`, `test_agent_own_email.py`); decides alone (no council/panel).
