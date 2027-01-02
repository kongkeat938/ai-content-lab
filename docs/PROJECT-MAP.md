# PROJECT-MAP — yt938-2 (the one map; read this before creating anything)

**Project:** `yt938-2` — run 3 Thai YouTube channels toward monetisation (YPP).
**Goal:** YPP = **1,000 subscribers + 4,000 long-form watch-hours / 12 months**.
**Steer by:** long-form watch-hours/week + `retention@2min` (Shorts do NOT count toward YPP).
**Decided by ak alone (2026-11-29):** K lifted every rule that only constrained permission and
retired PC1; what binds is only what protects the goal -> `docs/DECISION-2026-11-29-autonomy.md`.
**Where the hours actually come from (live 28-day measurement + the arithmetic to 4,000 h):**
`docs/PLAN-YPP-2026-11-29.md` -- RELATED_VIDEO 5.0 min/view, PLAYLIST 9.7, YT_SEARCH 0.23, Shorts 0.20.
`docs/YPP-DISTANCE-2026-12-27.md` -- the measured distance to both bars (long-form 365 d, subs net),
why the channel total was wrong, and what the numbers say the bottleneck is.
**Focus:** **dharma** (96% of long-form watch time). **genx** = Shorts engine + subs.
**PCSEV** = ch4 (internal slug `kongkeat-story`), **LIVE** (@PCSEV). Paused 2026-11-12,
**UNPAUSED 2026-11-13** on K's order — `content/PAUSED` has no active line.
**Direction (measured live 2026-11-21):** เกร็ดความรู้/วิทยาศาสตร์ "ทำไม…" — the 5-step
P/C/S/E/V explainer, Shorts-first (12/12 newest uploads are `#Shorts`); the family/story genre
is retired (its 4 long-forms are published and the queue is closed).

> Rule (K, 2026-11-13): **search this map first. If a thing already exists, use it —
> do not create a second one under a new name.** New file? add it here in the same commit.

> **STATUS 2026-11-21 (measured, not a doc claim) — there is NO `content/STOP` file (removed at
> `eec3d78` on K's order), but **29 workflows are `disabled_manually`** (9 active), so no rail
> produces or uploads on its own. Standing shape: **manual production by ak; K orders every
> upload**; a deliberate manual run passes `CONTENT_STOP_PATH=/tmp/nostop`. Do NOT re-enable the
> rails without K. The NEW system K is building = VIDEO-SYSTEM-NEW (spec
> `docs/VIDEO-SYSTEM-NEW.md`; recovered code + gaps in `recovered/VIDEO-SYSTEM-NEW/`, see its
> README).**

> **Durability (K, 2026-11-21 — the pod is recycled, so loose work is lost):** a session MUST
> leave the repo pushed. `scripts/durability_guard.py` FAILS on an uncommitted/unpushed tree or
> an untracked vault/queue; `scripts/restore_env.sh` reinstalls the AI libs after a recycle
> (weights download on first use, so nothing big lives only in the pod). Test proves it can fail.

> **GitHub push needs no human (2026-11-22):** `scripts/gh_auth.py status|setup|push` restores the
> credential from the KV vault (`ak.github.token`) with `OPENHANDS_API_KEY` alone — `GITHUB_TOKEN`
> is read-only and the classic PAT was revoked. Push through it, not raw `git push`: `gh` hands
> git the read-only env token first (403 "denied to kongkeat938"). Revoke the grant at GitHub →
> Settings → Applications → Authorized OAuth Apps → gh CLI.

---

## 1) The rails that matter (10 workflows; 30 were retired 2026-11-29)

The cut rule: a rail earns its place only if it **uploads a video, moves a counter,
or writes a document someone reads** -- and its own cron can do the job. The
foreman/watchdog dispatcher pair, the rogue-guard, the packaging rails
(branding/playlists/thumbnails), the ch4 set, the one-shot recovery rails and the
prospect rail were all deleted with their guards (git history keeps them:
`git log --diff-filter=D -- .github/workflows/<name>.yml`).

| Workflow | When (UTC) | Does | Goal link |
|---|---|---|---|
| `publish-shorts.yml` | **09:30/13:30/17:30** (moved 2026-12-24 from 01/09/17:30) | uploads Shorts (writes the playlist link itself). The 01:30 slot sat 17.5 h into the quota day and never once succeeded: measured 12-23..24, both channels silent ~24 h because `ai-label` (4,000 units) and `covers-daily` (5,000) spent the fresh quota at 08:05/08:20 and the evening upload went BLIND on a 403. **Publishing now runs first, upkeep after** (`ai-label` 20:05 at 40 clips, `covers` 21:20 at 10); guard `test_quota_order.py` reads the cron lines and fails if upkeep fires before the last publish slot | reach + subs |
| `publish-batch.yml` | `17 */3` + push on a manifest | uploads ready long-form for **both** channels (matrix dharma/genx, one queue each); every upload takes the next free 19:30 Bangkok slot and records it on the entry, so two files can never share a minute | the long-form pipeline; guard `test_publish_batch_channels.py` (a build must have a publisher) + `test_publish_slot.py` |
| `night-compilation.yml` | Mon/Wed/Fri 02:17 | builds dharma compilations, **≤ 120 min** (a set is one pass of the 10-angle arc = 8-10 pieces ~250 Thai words; measured 2026-12-24, r214 built 703 s from 251 words = 21 words/min, i.e. mostly bed, and the audio gate refuses a bed over 2x the narration -- so `pieces=20` cycles the arc and is the way to a 40+ min voice-filled file; guard `test_gen_night_stages.py`) (measured 2026-11-29: 90 min -> 209 runner-min, 120 min -> 239 = 2.33 min per content min, ledger `docs/night-runs.json`; xfade merges ≤ 6 streams a pass) | **watch-hours engine** |
| `add_release_to_manifest.py` `--theme-from-content` (2026-12-15) | called by both long-form rails | **one title = one video**: the middle of the title is the set's own opening line (`ธรรมะก่อนนอน 90 นาที · นอนไม่หลับใช่ไหม · หลับลึกถึงเช้า`), and the cover carries only that hook (<=34 chars) lifted to a mean-luma floor of 45. Measured 2026-12-15: five live dharma long-forms shared 76 of 80 title characters, differing only in `ฉบับที่ N`, and reach fell 186 -> 71 -> 101 -> 88 -> 9 views; the newest cover was a near-black frame with three lines of small text | reach; guards `test_distinct_titles.py` (fails if two sets build one title) + `test_cover_legible.py` (fails on a dark or over-long cover) |
| `refresh_covers.py` `--channel --retitle --apply` (2026-12-15) | operator tool, run by hand | **a cover that repeats another video is a defect**: measures every live cover (8x8 mean-abs-diff + mean luma), re-cuts the ones that repeat another (`d8 < 3`) or sit under the luma floor, gives a generic rail title the set's own hook, and keeps the previous cover in `assets/branding/prev/` so it is reversible. Measured 2026-12-15 before: 3 pairs of live long-forms shared one cover picture (`night_dharma_01.jpg` literally served two videos) and 4 covers sat at luma 16-40; after: dharma 0/55 pairs and genx 0/105 pairs below d8 3.0, every cover luma >= 45 | reach; guard `test_cover_distinct.py` (fails if two videos cut from one photo still look alike). ch4 story covers are a different job: `regen_covers.py` rebuilds them from each episode's own mural, and it does not measure the live result -- run `refresh_covers.py` to see what is actually up |
| `ledger-lint.yml` (new 2026-12-23) | on every push that touches `content/*.json`, `content/reception/*` or `scripts/*` | the cheap ledger guards only (no ffmpeg, about a minute): `test_manifest_ids`, `test_angle_pool`, `test_ai_label`, `test_ai_label_on_upload`, `test_publish_shorts_cap`, `test_rail_channels`, `test_workflow_yaml`. The full suite runs only when `scripts/**` changes, so a ledger defect used to sit in main until someone read it -- measured 2026-12-23: `ch2_shorts.json` held both `358` and `live-<id>` for one upload from 08:47 and nothing noticed | the ledgers are the dedupe source of truth; a duplicate costs a slot |
| `rail-due.yml` (was `longform-due.yml`) | hourly | reads each rail's own cron and dispatches a run when a fire came and went with none (grace 120-240 min, never while one is queued) -- the cron dropped 3 builds on 2026-11-21..27 and stopped `publish-shorts` for 20 h on 2026-12-01 | keeps the watch-hours engine and the Shorts drip fed; `scripts/longform_due.py`, guard `test_longform_due.py` |
| `longform-standard.yml` | manual dispatch | approved `longform_clip.py` on a runner, gated by `clip_standard`; **never uploads** | long-form lever |
| `grow-shorts-pool.yml` | daily 22:00 | writes the next Shorts scripts | feeds publish-shorts |
| `counter-ledger.yml` | 04:43 | invariant counter | **the proof meter** |
| `progress.yml` | 07:12 | distance to YPP | scoreboard |
| `watch-hours.yml` | Mon 06:17 | long-form hours split | scoreboard |
| `analyze_retention.py` (new 2026-12-09) | by hand: `python3 scripts/analyze_retention.py` | one row per long-form clip from YouTube Analytics -- keep at 60 s / 2 min / 50% / end, verdict against `TARGET_2MIN`; writes `docs/RETENTION.md`, duration via `yt_duration.seconds` | which clip opened badly, not the channel average |
| `selftest.yml` | daily | drives the real paths headless | the machine can fail |
| `tests.yml` | code push + daily 18:20 | the suite (narrowed from every push) | the net |
| `content/STOP` | honoured by every builder **and the two publishers** (`test_kill_switch.py`) | kill switch | stop means stop |

| `publish-motion.yml` (`publish_motion.py`) | on demand (workflow_dispatch) | ships an animated-still Short through the SAME gates as publish-shorts: cap, gap, `short_standard` gate, bed ledger, `record_key` namespacing | a livelier Shorts shape (reach) that cannot dodge the Shorts rules |
| `make_motion_short.py` (the builder behind that rail) | called by the rail | layers match the story's `genre` -- dharma/genx = calm (twinkle + petals, no mascot, no glow disc), knowledge = a mascot dancing to the beat | the visual itself |
| `longform-standard.yml` (new 2026-11-21) | **manual dispatch only** (`spec`, `out`) | runs the approved `longform_clip.py` on a GitHub runner (not the pod: two pod runs died ~19 min in), gates it with `clip_standard.py`, and puts the MP4 on a Release + artifact for K. **Never uploads.** | the long-form watch-hours lever |
| `content/standard/pcsev_long_01.json` (new 2026-11-29) | built by `longform-standard.yml` | **PCSEV long-form**: 12 "ทำไม" curiosity topics, 204 narration lines, 12 AI scene prompts, ~12 min at 4K. Written by ak (no panel), validated by `test_story_specs.py`. K's 2026-11-29 request re-opened PCSEV **production** (the channel is still paused for publishing; a build is not a publish) | PCSEV watch-hours without Shorts |
| `content/exports/pcsev_long_01_prompt.txt` (new 2026-11-29) | paste-ready | the same PCSEV script as 12 scene blocks (image prompt + Thai narration) for an external AI video tool (K: "th pass ai"); generated from the spec, never hand-edited | K can build the same clip off-rail |
| `content/exports/pcsev_shorts_01_prompt.txt` (new 2026-11-29) | paste-ready | the same PCSEV topics as **5 Shorts** (9:16, 29-39 s measured at 9.07 chars/s), one topic per clip, hook in the first 2 s -- K asked for the Short shape "ไม่แน่ใจ" | try the reach format without the 4K render |
| `assets/music/bed-lyria-*.mp3` + `docs/AIPASS-2026-11-29.md` (new 2026-11-29) | picked like any other bed by `make_compilation.py` / `build_night.py` | **10 fresh music beds from AiPASS (Lyria 3 Clip)**, 29-31 s each, one per mood (calm/dharma/knowledge/rain/hopeful/mystery/sad/folk/lullaby/suspense). They pass `test_music_beds.py` (real music, not tones) and are ~-12 LUFS / up to +1.1 dBTP, so a build must mix them down to the -14 LUFS bed level. The doc records the account's measured capability map: **video and image models are disabled on this account**, only music + text models work | new, non-repeating beds for long-form without buying a library |
| `long_bed.py` (new 2026-11-29) | `--minutes N --out X [--generate]` | joins the 3-min Flow songs into ONE bed (crossfade 6 s, two-pass -14 LUFS) because a 2-hour build would otherwise loop one song ~40x. Measured: 23 songs -> 60.6 min, -14.4 LUFS, TP -3.1 dBFS, still music; the joined 87 MB file is **not** committed. `night-compilation.yml` builds it in CI with `long_bed_minutes=60`. **The night rail refuses minutes > 120** (measured 2.33 min of runner per content minute, 330-min job, ledger `docs/night-runs.json`; the earlier 2.9 came from a 30-min build where fixed cost dominates) | sleep videos whose music does not repeat |
| `flow_session.py` + `test_flow_session.py` (new 2026-11-29) | `save` after a login, `restore` in a fresh pod **before** launching Chromium, `status` to ask the tab | keeps the Google login for Flow Music + Gemini across pod resets: the CDP profile is `/tmp/chrome-profile2` (dies with the pod), so its session files (~84 KB: Cookies snapshotted through the sqlite backup API, `Local State`, Preferences, leveldb) are stored in the KV vault as `ak.google.browser` in **3 chunks** (a single value answers **413** above ~112 KB), sha256-checked on restore. Verified 2026-11-29 by restoring into a *fresh* profile and launching a second Chromium: Flow Music opened **"Welcome back"** with K's track list. The guard FAILS on a profile with no Cookies, an empty cookie store, or a blob that restores blind | no more one-login-per-reset; K taps once, ak works for hours |
| `flow_music.py` + `assets/music/bed-flow-*.mp3` (new 2026-11-29) | by hand: `python3 scripts/flow_music.py --bed --name <name> "<prompt>"` | **full-length songs from Google Flow Music** (`labs.google/fx/tools/music-fx` -> flowmusic.app, free plan, Lyria, Google account login). Drives the signed-in tab over CDP: types the prompt, clicks Generate, then take menu -> Download -> MP3, and **refuses the bed** unless `test_music_beds.measure` says music (exit 4). Measured 2026-11-29: 5 songs, 2:47-2:57 each, share 0.023-0.053, partials 12-180 -- 4-6x longer than the 30 s AiPASS Lyria clips, so a 2 h sleep video loops ~40x instead of ~240x | new non-repeating beds at zero cost |
| `tts_gemini.py` (new 2026-12-21) + `tts_probe.py` + `test_narrator_order.py` | `tts-probe.yml` on demand; the narrator chain in `make_audio.synth_auto` | Gemini TTS provider (24 kHz PCM -> mp3) inserted ahead of gtts; the auto order is openvoice -> fish -> **edge** -> gemini -> gtts; the build records `provider` per piece and `REFUSE_GTTS=1` (set in `night-compilation.yml`, `genx-longform.yml`) fails the build when only the robotic voice answered | the voice is the product: every long build until 2026-12-21 shipped on `voice: gtts` while edge-tts answered from runners |
| `watch_hours.py` (new 2026-12-21, a tool) | daily `analytics.yml` 15:30 Thai | reads `estimatedMinutesWatched`, `subscribersGained`, `averageViewDuration` per channel from the **YouTube Analytics API** (the Data API has no watch time). Writes `content/analytics_ledger.json` + `docs/ANALYTICS.md` with hours, h/day, days-to-4,000, subs, days-to-1,000, avg view seconds. Refuses a snapshot whose lifetime counters fell | the YPP progress counter -- the only number that answers "are we getting closer?" |
| `fix_language.py` (new 2026-12-21, a tool, not a rail) | daily via `ai-label.yml` (20/run) | sets `defaultLanguage`+`defaultAudioLanguage` to `th` on posts that say `en-US` (measured 431 of 790). `videos.update` REPLACES the whole snippet, so the tool writes back every field it read; each write is checked against the write echo. 50 units per clip, ledger `content/language_fixes.json`, `--limit` keeps the day's uploads funded | Thai audio declared Thai, so YouTube targets Thai viewers |
| `audit_posts.py` (new 2026-12-20, a tool, not a rail) | on demand / `post-audit.yml` | **every post against its manifest**: privacy, duration, views, chapters, TTS note, playlist membership, language, definition, duplicate titles, and whether the id is in `content/ai_labels.json` (the A/S flag is write-only, so the ledger is the read path — a post outside it is reported as NOT labelled, never "unknown"). All four channels by default; ~2 units per 50 videos. Writes `artifacts/post_audit.json` + `docs/AUDIT-POSTS.md` with a **PARTIAL** banner when a channel cannot be read | answers "ทุกโพสต์เป็นอย่างที่เราบอกไหม" with numbers |
| `agent/` -- state.json, lessons_learned.md, changelog.md (new 2026-12-29) | ak อ่านก่อน Preflight ทุก ciclo | สถานะภารกิจ + KPI baseline ที่วัดสด (YPP hours, AVD, คิว) + quota + lessons แบบ append-only + changelog ของ self-upgrade. **ไม่ใช่สำเนาของอะไร**: ตัวเลข KPI ยังมาจาก `docs/counters.jsonl` (ความจริง) และ `retention_check.py` (AVD) — `agent/state.json` เก็บเฉพาะ baseline/สมมติฐานที่ยังไม่ปิด | กันการตัดสินใจจากตัวเลขที่ตีความผิด |
| `longform_cadence.py` (new 2026-12-22, a gate) | called by `publish_batch.py` before every upload | **one long-form per channel per Bangkok day**: counts the channel's own uploads playlist (1-2 units) and defers a second upload to the next tick. Measured 2026-12-22: four dharma long-forms went live in one morning at 0-2 views each while the same channel's Shorts reached 79-938 | guard `test_longform_cadence.py` (Bangkok boundary + the wiring itself). Also `test_af_longform_specs.py`: a mural spec that is short, repeats a picture, lacks a licence or carries Latin in the narration FAILS before a 45-minute render |
| `ai_label.py` (new 2026-12-19, a tool, not a rail) | by hand, daily | **YouTube "Altered or Synthetic" disclosure**: `videos.list` never returns `containsSyntheticMedia` (write-only), so the tool sets it with `videos.update` (whole writable status back, never just the flag) and records the **write echo** in `content/ai_labels.json`. Measured 2026-12-19: **791 uploads, 0 labelled** (no publisher ever sent the flag); 129 labelled since, one per channel in turn. Costs **50 quota units per clip** (791 = 39,550 units, ~4 days at 6,000/day), so `--limit` defaults to 40 and uploads keep their 1,600. Guard `test_ai_label.py` (16 checks) + `test_every_publisher_gates.py` fails any uploader without the flag | compliance: AI content must be disclosed or YouTube can penalise the channel |
| `gen_video_ai.py` (new 2026-12-19, a tool, not a rail) | by hand | **real text-to-video** from the free HF Space `Lightricks/ltx-video-distilled` (`gradio_client`, no account): N prompts -> N shots -> crossfade join -> optional bed at -14 LUFS -> metadata json (per-shot seed, sha256, motion). Measured 2026-12-19: 720x1280 3 s = 16.0 s wall; a shot whose frames do not move is refused (motion floor 0.15); a failed shot writes NO file. The free ZeroGPU allowance is **per IP and about 3 calls**: a 3 s shot reserves 120 s of GPU, an 8 s shot 150 s, then the Space answers `You have exceeded your ZeroGPU quota`. `--from-shots DIR` finishes a run after the wall. Output is 720x1280, so it is a **motion insert** for the 4K timeline, never a 4K master (`upload_gate` refuses it as one). `--slow F` (motion-interpolated) and `--size WxH` turn three scarce shots into screen time, and the bed goes through `make_short.mux_guarded` so the **muxed** true peak clears the house gate. Demo: `docs/portfolio/media/genvideo_dharma_motion_14s.mp4` -- three real shots (mountain fog, temple incense, candle flame) at 2x slow motion: 1080x1920, 14.30 s, 30 fps, -14.0 LUFS, TP -2.9 dBFS, motion 3.19 / last-quarter 3.46. **Known limit, measured:** `clip_standard.measure_shots` reads this piece as **1 look** (baseline 20.45 with fades vs 16.49 without) because its ratio assumes within-shot motion is small, and smoke/fire break that -- so an AI-motion piece is refused as a slide-show until the shot metric is fixed. Do not upload one yet. Guard `test_gen_video_ai.py` (27 checks, fails when `MOTION_FLOOR` is removed) | new motion for Shorts/long-form that a still cannot give |
| `make_ambient_video.py` (a tool, not a rail) | by hand | stitches real b-roll (`fetch_broll.py`, Coverr) into one long 1080x1920 ambient video, looped to `--minutes`, bed at -14 LUFS | the "join clips + 3-min music" edit K wanted, done headless |

| `make_mv.py` + `mv_run.py` (MV series, new 2026-11-22) | by hand, repeatable | builds a music video: **fresh art per MV**, gated (-14 LUFS, TP<=-3.0, 1080p tv), published, and stamped image->MV->URL in `content/art_ledger_mv.json`. Art source chain: gemini image -> pollinations -> procedural `generative_art.py` (both AI routes were down 2026-11-22: 429 quota / 503). Guard `test_mv_fresh_art.py` FAILS on a reused image, a missing stamp, a missing file, or an unverified video | long-form watch-hours without narration |

| `check_duplicates.py --apply` (duplicate cleanup, 2026-11-28) | on demand, then the plain run is the gate | a repeated **title** on one channel is a duplicate, not a remake (`remake_shorts.py` parks the old clip as unlisted). `--apply` keeps the copy with the most views and **unlists** the others (never deletes), writing `content/privacy_ledger.json`; `--set-public <id>` puts a clip back and records why. Guard `test_check_duplicates_apply.py` (keeper by views, unlisted twins ignored, a repeated playlist id is one video, the keeper is never unlisted, only `privacyStatus` changes) | **one live title = one video** |
| `content_ledger.py` (story no-repeat, new 2026-11-22) | checked by `build_night.py` before every render, stamped after a passing gate | `content/content_ledger.json` records each video's parts (text sha256), music bed, visual arc and title. A part that already aired makes the build exit 3. `check` fails on a shared part, a repeated title or a repeated bed on one channel; 18 older videos sit in `unverified` with the reason (no source field existed). Guard `test_content_no_repeat.py` | **the "new story every clip" rule** |
| `upload_gate.py` + `purge_sub4k.py` (K's 4K rule, new 2026-11-23) | called by `publish_shorts.py`, `publish_youtube.py`, `standard_clip.py` and `writers_room.py` before every upload; `purge_sub4k.py --dry-run --dirs` sweeps the disk | **4K only** (a Short ≥2160x3840, a long ≥3840x2160; a 1080p file is refused, not "almost 4K") **and nothing repeated**: md5 picture, music-bed id, script n-gram ≥45%. A cached sub-4K build is rebuilt, never re-uploaded. `purge_sub4k.py` exits **2 BLIND** without ffprobe. Guards `test_upload_gate.py`, `test_all_builders_4k.py` (every builder renders 4K), `test_no_repeat_paths.py` | **the upload bar** |
| `scripts/gm.py` (new 2027-01-02) | any job: `gm.py ask "<q>"`, `gm.py review <file>`, `gm.py facts` | **standing Gemini advisor**: every question carries a measured facts pack (watch-hours, active channels, long-form split, money plan) and answers are logged to `agent/gm_notes/`. It proposes, never judges — `test_gm.py` fails if a publish path imports it or if the facts pack goes empty. Settings that matter: `gemini-3.5-flash` + `thinkingBudget: 0` (2.5-flash = 404, 3.1-pro = 0 free tokens). Protocol `docs/GM-PROTOCOL-2027-01-02.md` | a second pair of eyes that cannot rubber-stamp |
| `content/CHANNELS_ACTIVE.json` + `scripts/channel_scope.py` (new 2027-01-02) | read by `publish_shorts.py`, `publish_youtube.py`, `counter_ledger.py` and `measure_channels.py`; `channel_scope.py <slug>` by hand | **the one place a channel is added or retired** (K, 2027-01-02 18:18Z: "ทำช่อง pcsev ช่องเดียวเท่านั้น"). `kongkeat` (ch4 PCSEV) active; `dharma` + `genx` retired, their scheduled rails carry no cron and are disabled in Actions. Guard `test_channel_scope.py` fails on a second active channel, on a retired channel a publish path would still upload, or on a schedule that fires for one; `test_daily_engine.py` fails on a retired rail that still has a cron; the brain's `tools/af_channel_scope_check.py` fails when this file and K's recorded order disagree | scope cannot drift |
| `script_dup_guard.py` (new 2026-12-28) | `build_night.py` before the audio step; `--candidate DIR --corpus content` by hand | refuses a narration that **repeats a published script**, before the four-hour render: character 6-gram Jaccard ≥ 0.35 (calibrated from 60 samples over 2,009 scripts: max legitimate 0.254, copy 1.000), exit 1 refuse / **2 BLIND**. `--allow-similar` overrides. Detail `docs/SCRIPT-DUP-GUARD-2026-12-28.md`; guard `test_script_dup_guard.py` | stops repeat volume, which correlates with 0 views |

| `watch_listen.py` (K's rule, 2026-12-03: ดูและฟังจริง ๆ ก่อนอัพ) | run by `publish_shorts.py` (`review_clip()`) right after a clip is built and before `upload_gate` reads the verdict; also `--video <file> --record` by hand, and `selftest.yml` runs it on a real 4K Short | two layers: ffmpeg measures what cannot be argued with (no audio stream, silent audio, frozen picture, black frame) and a model answers only what a metric cannot (does the picture match the story, is the Thai text readable). Exit 0 PASS / 1 REFUSE / **2 BLIND** — a blind review writes no file, so `upload_gate.review_problems()` refuses the upload. Guards `test_upload_gate_review.py` | **nothing uploads unwatched** |
| `pcsev-short-af.yml` -- the selector + the refusal ledger (fixed 2026-12-29) | daily 05:15Z, `file=next` | `af_shorts_next.py` picks the oldest unpublished Short, and now **skips a clip the gate already said no about**: its parent render is `held`/`held_unwatched`/`blocked` in `content/ch4_publish.json`, `af_upload.py --refuse-record` wrote it into `content/af_shorts/refused.json`, or its title repeats one already offered (one live title = one video). Measured 2026-12-29: ten red runs **on the same clip** (`pcsev_52091438797_s0`, cut from a long-form held for "audio stops at 7 kHz") because a refusal recorded nothing and the selector handed back the oldest path every run -- one bad clip at the head blocked every clip behind it. A refusal now exits 0 with a notice and records the verdict, so the next run moves on. **The refusal code must be the number 3** (`REFUSED_EXIT_CODE`): `SystemExit("3: held unwatched")` exits 1, measured the same day -- the verdict was recorded and pushed yet the rail stayed red, because it compared `rc` with 3. Guards `test_af_shorts_next.py` (held parent, refusal ledger, duplicate title, exit 3) | the Shorts drip |
| `content/af_longform/<episode>/spec.json` -- the mural queue | written by ak, gated by `test_af_longform_specs.py` | one `explainer` spec per planned long-form, 13-17 sections of Thai narration + one distinct Commons frame each. **The queue floor is now 2 unbuilt specs** (`MIN_QUEUE`), because a queue of one is dry the moment the build records its manifest row: measured 2026-12-22 (3 red builds), 12-23 (5), 12-27 (5) and 12-28 -- each time exactly one spec was left. `ramakien_22` (evidence over words, 18 sections -- written by the 09:00Z wake), `ramakien_23` (water drawn as repeated curl lines, 7,369 chars = 8.5 min) and `ramakien_24` (gold only on the figures, 7,397 chars) were queued 2026-12-29; 23 and 24 use the unused Thai-titled frames 63-92 of 303 so they do not repeat 21's pictures. **The queue was dry on 2027-01-02 (0 unbuilt, the guard failed and `pcsev_next_story` printed 'no mural story queued')**; `ramakien_29` (how one panel shows outside and inside the wall at once, 25 sections, 7,388 chars = 8.6 min) and `ramakien_30` (why faces are never smiling or weeping, 27 sections, 7,384 chars) were queued that morning, taking the least-reused mural frames so the two share no picture with each other | the funnel that keeps pcsev-af fed |
| `af_pcsev_dry_run.py` (new 2027-01-02) | by hand, before an episode is committed to: `af_pcsev_dry_run.py <spec> --images-dir DIR --out-dir DIR --seconds 60` | one short end-to-end pass (spec -> motion -> subtitles -> covers -> `av_audit`) that **never uploads**: the full-episode estimate comes from a measured segment instead of hope. A missing narration track is `av_audit` doing its job, not a render failure. Guard `test_project_map.py` (a live script must be named here) | the cost measurement before a 4K render |
| `af_longform_build.py`, `af_render_voice.py`, `sense_manifest.py`, `audit_drill.py` (kept, no rail yet) | on demand | 4K landscape explainer from a sectioned spec with Commons licences in the description; measure every clip we still hold (YouTube will not serve the file back, 403); a blind audit drill that seeds one real defect and grades the catch | **kept tools** |
All rails are GitHub Actions only (the pod is recycled when idle). Kill switch = `content/STOP`.

## 2) The one login path (do NOT add a second)

- **Headless (no human, the normal path):** `scripts/yt_auth.py` — refresh token in a repo
  secret. `scripts/fetch_secret.py NAME` pulls any repo secret onto the pod (encrypted transit,
  `.github/workflows/cred-transport.yml`). `scripts/revoke_token.py SLUG` proves a leaked token is
  dead (tri-state: "not measured" never reads as "dead").
- **K's phone — the ONLY path that asks K (new 2026-11-22):** `scripts/yt_auth_device.py` — Google
  device flow. ak prints `https://www.google.com/device` + an 8-character code; K types it on the
  phone and taps Allow (the phone's autofill and biometrics do the rest). **Never** ask K to log in
  through noVNC/PC1: on a phone the remote screen cannot be scrolled or zoomed and reaching the
  password field is a fight (K, 2026-11-22). Guard `scripts/test_yt_auth_device.py`.
- **Pod browser login (only when Studio needs it):** `scripts/pod_account_login.py`
  (`--from-secret` reads `OWNER_LOGIN_PASSWORDS`). Password is **never** typed by hand or by K.
- **Do not** add another login script. `scripts/legacy/pod_mail_login.py` was a duplicate → archived.

## 3) Where the truth lives (do not duplicate these)

- The Shorts→longform loop (K, 2026-12-28): `docs/SHORTS-LOOP-2026-12-28.md` -- the step table,
  the three places "ห้ามภาพซ้ำ" is enforced, and the cadence. The re-edit itself is
  `scripts/compile_shorts_to_long.py`; which Shorts are already spent lives in
  `content/<ch>_compilations.json`; guard `scripts/test_compile_shorts_to_long.py` (5 checks,
  real ffmpeg build, refuses too-few / byte-identical / same-picture / spent Short).
- Goal + rules: `docs/GOAL.md`, `AGENTS.md` (root only), `docs/DECISION-*.md`.
- The hourly wake: `scripts/brain_wake.py` (snapshot: rails_asleep / orphaned_clips / heartbeat_error)
  over `scripts/heartbeat.py` (per-rail cadence). Blind is not green: a heartbeat that exits 2
  (no GITHUB_TOKEN) and a stale `/tmp` report both make the wake **refuse**, never say ALL GREEN.
  A clean check also **closes the `brain-check:` issues it opened** (`close_issues()`), or the
  alarm goes always-red. Guard `test_brain_wake.py`.
- Alert lifecycle: `scripts/alert_issue.py` opens one issue per exact title and closes it when the
  rail recovers (`--close` on success). The workflow that calls it must hand it a real token --
  measured 2026-12-15, `GH_TOKEN: ${ secrets.GITHUB_TOKEN }` (one brace) stayed literal, the step
  printed BLIND, `|| true` hid it, and 180 stale issues stayed open. Guard `test_workflow_yaml.py`
  (sweeps every workflow for a `${` that names a context but is not `$&#123;&#123;`).
- Covers: `refresh_covers.py` (long-forms: repeats, luma, generic title) and
  `refresh_short_covers.py` (Shorts: the 9:16 strip out of YouTube's 16:9 canvas, 9px median
  filter so the TEXT is not what gets compared, 32x32 cosine >= 0.95 = one picture, luma < 45
  = dark; re-cuts everything that fails, keeps every kept cover < 0.90 from the others).
  Daily rail `.github/workflows/covers-daily.yml` (15:20 Thai) spends 100 `thumbnails.set`
  a day -- 50 quota units each -- and resumes from `content/short_covers_recut.json`.
  `docs/COVERS-2026-12-15.md` records the 15 cleared covers and the 7 unreadable ids.
  A manifest video_id the channel does not hold is a `DEAD ID` (publish_batch exits 1;
  guard `test_publish_dead_id.py`) -- measured 2026-12-15 on `ch1_auto_202651_g139`.
- Cover text layer + the only copy of the image prompts: `docs/COVER-SPEC-2026-12-29.md`
  enforced by `scripts/cover_compose.py` (guard `test_cover_compose.py`, 9 checks, gradient check
  proven to fail). Owns *text on a background* only — `gen_cover_image.py` makes the background and
  `make_cover_youtube.py` keeps the PCSEV poster card. Not yet on a rail (manual two commands).
- The five-step cover chain (K's pipeline): `scripts/auto_cover.py` — (1) background, (2) A+B text
  layer, (3) pre-upload guard (2 MB, id shape, near-duplicate via `thumb_gate`), (4) `thumbnails.set`
  through `set_thumbnails.set_thumbnail` (never re-implemented), (5) artifact + one `docs/quota_log.jsonl`
  line. Both variants are composed in `work/covers/.staging-<id>-<pid>/` and moved in only after the
  guard passes on **both** (size < 2 MB, 1280x720, upload candidate must be `cover_A.jpg`, near-duplicate
  via `thumb_gate`). Guard `test_auto_cover.py` (13 checks, dry run must spend 0 units). Manual today;
  the rail wiring is the next cycle.
- The metadata gate that stands between a script and the upload: `scripts/metadata_guard.py`
  (new 2026-12-29, guard `test_metadata_guard.py`, called by `publish_shorts.build_description`).
  Fatal = a hire/portfolio link or a video id that belongs to the other channel (exit 3, the item is
  not uploaded); warn = title cut mid-word, `open · body · breath` slug lists, a minute in the title
  that disagrees with the file, banned openers. It exists because K read both channel pages and found
  all four on live Shorts, plus `test_portfolio_prices.py` was *requiring* the hire link until now.
- The metadata **and hook** gate K ordered (2026-12-29): `scripts/af_metadata_and_hook_guard.py`
  (guard `test_af_metadata_and_hook_guard.py`, 20 checks, every rule proven to refuse). It escalates
  the rules K named to **blocking** (title > 75 chars or cut mid-word, banned opener, English slug
  list, cross-channel link, minute count vs ffprobe, selling line) and adds the two `metadata_guard`
  cannot see: a **physical instruction inside the first 60 s** (dharma) and the **hook shape the
  episode index asks for** (genx, `scripts/hook_shapes.py`, five shapes rotated by `episode_index % 5`).
  Wired at two chokepoints: `af_longform_build.main` **before the first TTS call** and
  `publish_shorts.main` **before `videos.insert`**. BLIND (no ffprobe / unreadable file) = exit 2.
- The five GenX hook shapes: `scripts/hook_shapes.py` — สถานการณ์จริง / ความจริงสวนกระแส 40+ /
  คำถามแทงใจ / อุปมาเรื่องสั้น / เช็กลิสต์ 3 สัญญาณ, chosen by the number of scripts already in the
  pool. The permission hook ("คุณมีสิทธิ์ / คุณไม่ต้อง / คุณอนุญาต") is banned in the prompt, in
  `gen_short_scripts.valid()` and in the gate.
- The retention number that decides watch-hours: `scripts/retention_check.py` (kept@2/10/25% per
  long-form from `audienceWatchRatio`; guard `test_retention_check.py`). Measured 2026-12-15:
  73-82% of every long-form audience leaves inside the first two minutes and a 3-9% tail stays
  for hours; the watch time that counts comes from RELATED_VIDEO at 3.4-4.0 min/view. Read
  `docs/RETENTION-2026-12-15.md` before changing a long-form opening.
- The hourly view meter: `scripts/af_hourly_watch.py` reads the public watch page (no credential);
  when YouTube answers 503 it falls back to the uploads playlist through the Data API, and when
  neither answers it exits 2 BLIND rather than recording zero. Guard `test_af_hourly_watch.py`.
  Rail `pcsev-hourly.yml` (installs the google client for the fallback).
- Money math + the four income paths ranked: `docs/DECISION-2026-11-27-money-math.md`
  (live subs/views per channel, distance to YPP, why the bottleneck is sending the offer).
- The one sales step left: `docs/FASTWORK-LISTING-2026-11-27.md` — paste-ready gig fields, prices
  generated from `content/packages.json`, the delivery runbook, guarded by `test_portfolio_prices.py`.
- Goal consults / panels: `docs/CONSULT-*.md` (the brief + the answer, incl. the measured numbers)
  and `docs/PANEL-*.md`. `docs/GROWTH-PLAN-*.md` is the plan that follows a consult. The latest
  goal consult is `docs/CONSULT-2026-11-18-goal.md` (Gemini alone) — it also records where
  Gemini's advice **conflicts with the measured data** (genx subs).
- Client offer + outreach pack: `docs/OFFER-2026-11-25.md` (packages, prices, paste-ready Thai
  message, 12 measured prospect channels, the send-it-yourself constraint, 30-day stop rule).
  Demo assets: releases `demo-shorts-2026-11-25`, `demo-story-2026-11-25`.
- Customer demand: `prospect_discover.py` reads public request pages (freelancer.com,
  craigslist, freelancermap, HN Algolia), honours robots.txt, keeps the URL + found/checked
  dates, dedupes, and expires 404s → `content/prospects_external.json`. Guard
  `test_prospect_discover.py`. Daily rail `.github/workflows/prospect-daily.yml` (02:00 UTC =
  09:00 Thai).
- Offers: `proposal_draft.py` scores each request (budget, format fit, volume, verified
  payment, deadline), refuses work we cannot do (animation/avatar/3D), quotes the canonical
  price and writes `content/proposals/<id>.md` with status **draft** — no send path. Guard
  `test_proposal_draft.py`.
- Price: `content/packages.json` is the only source (A 490/5, B 750/10, C 1590/20).
  `net_revenue.py`, `build_portfolio.py` and every draft read it; `test_portfolio_prices.py`
  fails when the doc or the page drifts.
- Portfolio: `docs/portfolio/index.html` (generated, GitHub Pages → /portfolio/) with three
  self-made samples in `docs/portfolio/media/`. `make_samples.py` renders and then gates them
  (1080x1920, 15-60s, audio present, -14 LUFS); guard `test_make_samples_gate.py` feeds it a
  bad file. Thai font `assets/fonts/NotoSansThai.ttf` (OFL) is committed so rendering does
  not depend on apt.
- Sales rail: `prospect_score.py` (0-100, writes `content/prospects.json` — these are
  **prospects, not verified buyers**), `outreach_log.py` (status + 14-day cooldown that also
  covers `declined`; orders go created→paid→delivered→approved/refunded, and `report` counts
  only money received), `net_revenue.py` (fees → net → orders needed for 5,200).
- Delivery: `deliver.py` packs clips+thumbs+`manifest.json` (sha256 each) into `<order>.zip`
  and reads the zip back to verify. Guard `test_deliver.py` (truncated clip must be refused).
- Durability: `restore_verify.py` exports the committed tree and checks the business state is
  in it (guard `test_restore_verify.py`); `run_tests.py` + `.github/workflows/tests.yml` run
  the whole suite on every push/PR. Guards `test_workflow_tag_safe.py` (tag push ≠ rail).
- Channel facts: `channels.json`, `.openhands/memory/topics/00-*.md`.
- Channel NAMES: a channel's main title is **not API-settable** — K sets it in Studio, so the
  repo *follows* the live name (verified quota-free from RSS / channel page / oEmbed). Single
  writer `scripts/set_channel_name.py` (`TARGET`); ch4 = **PCSEV** (@PCSEV). The bare genre word
  ("เกร็ดความรู้รอบตัว") stays in keywords/SEO — only the channel-name labels/phrases are PCSEV.
  Guard `scripts/test_ch4_channel_name.py` (fails if a rail would write the retired name back).
- Measured history: `docs/STATUS-<date>.md`, `docs/counters.jsonl` (the counter), `docs/HEALTH.md`.
  Latest: `docs/STATUS-2026-11-22.md` (live counters, 28-day LF watch-hours 82.7, the two new
  long clips got 4 and 2 views in 11 h = distribution is the bottleneck).
- Measured build cost: `docs/night-runs.json` (run id, content minutes, runner minutes) is the only
  source for the night-rail time budget. `test_longform_time_budget.py` derives the rate from builds
  of >= 60 min and FAILS when the ledger is missing, when the cap has no measured build, or when the
  cap cannot fit the 330-min job.
- **THE NEW SYSTEM — A/B generative-art → parallel-pipeline (2026-11-19; the newest production
  system — search here first, do NOT rebuild it under a new name).**
  - **A (render):** `python3 scripts/parallel_pipeline.py art --pool work/pool --count N` →
    `scripts/generative_art.py` (SD-Turbo 640→RealESRGAN×4 via `spandrel`) writes PNGs into the pool.
    Runs in this pod or in CI (needs `torch`/`diffusers`/`spandrel`).
  - **B (build):** `python3 scripts/parallel_pipeline.py clips --pool work/pool --stories content/motion/*.json`
    → claims a picture (never twice; `make_short.ledger_lock`) and builds a clip via `make_short` **with
    music**, gated through `short_standard.verify_short` (the same gate as upload). Reads `library_art`
    over HTTP (`ART_LIBRARY_URL`) when the pool is empty.
  - **Upload:** `publish-motion.yml` (`publish_motion.py`) ships an animated-still Short through the same
    gates (cap, gap, `short_standard`, bed ledger, `motion-<id>` namespacing).
  - **Proof it is decoupled:** `test_parallel_pipeline.py` blocks the renderer import → clips still build 4/4.
  - **Live state:** pool empty; the renderer deps are installed per run (`requirements.txt`, and
    `longform-standard.yml` installs torch CPU + diffusers + spandrel); `ART_LIBRARY_URL` unset.
    → to build clips now: render in CI (that is what the long-form rail does) or in this pod.
    **PC1 is retired (2026-11-29)** — it has no NVENC and an i5-2400, so it never was a throughput
    answer: `docs/DECISION-2026-11-29-autonomy.md`.
    Stories ready: `content/motion/01-04.json` (dharma×2, genx, knowledge).
  - **Depth-layered camera move (2026-12-10, not yet on a rail):** `scripts/parallax_short.py`
    (splits one photo into far/near layers and dollies between them, 1080x1920) and
    `scripts/parallax_ffmpeg.py` (the same move as a single ffmpeg `maskedmerge` pass, 4K).
    Built for the 3D look K asked for on 2026-12-11; nothing calls them yet, so they are
    named here rather than archived.
  - **4K stills source:** `scripts/fetch_commons.py` pulls Wikimedia Commons originals
    (Openverse proxies at ~1024 px, which cannot fill a 2160x3840 crop). Standalone CLI
    for now: `python3 scripts/fetch_commons.py --query "..." --out work/stills`.
- **The cap experiment (2026-11-28):** `docs/DECISION-2026-11-28-cap-experiment.md` — dharma runs
  2 posts/24 h while genx keeps 3 as the control; `daily_cap()` in `publish_shorts.py` reads the
  channel's own number (guard `test_publish_shorts_cap.py`). Decision rule and baseline inside.
- **The system audit (2026-11-28):** `docs/AUDIT-2026-11-28-system.md` — what exists, what the
  advisor layer was and that it is deleted, and which files still call an outside model.
- **Encode cost of the 4K master (2026-11-29):** `docs/ENCODE-2026-11-29.md` — measured 20 s of
  real 4K at each preset (medium 80 s / faster 49 s / veryfast 34 s, VMAF 96.4 / 95.4). The
  title pass is folded into the crossfade graph, so a master costs one encode instead of two;
  `standard_clip.SHOT_PRESET/MASTER_PRESET` are the single place the presets live, and
  `scripts/test_longform_encode.py` fails on an extra pass or a `medium` preset.
- The living index: `.openhands/memory/MEMORY.md` (<6,000 chars) → `topics/` → daily logs.
- **What already exists:** `docs/INVENTORY-2026-11-22.md` (repo/workflows/releases/issues,
  OpenHands conversations, and the capability map that names the owner of every job). Read it
  before creating anything — K, 2026-11-22: "เราเคยทำทุกอย่างมาหมดแล้ว".
- **How work runs now:** `docs/SYSTEM-STRUCTURE-2026-11-22.md` (L0 CEO ak decides → L2 build
  → L3 gate → L4 publish → L5 counter; the six rules; the loop stages and their preconditions).
  The L1 council and the worker team were **deleted** (K, 2026-11-28).
- **ak's own identity:** `docs/AK-IDENTITY.md` + `scripts/ak_mail.py` (ak's mailbox, KV vault).
- **ak decides alone (K, 2026-11-28):** no advisor registry, no council, no worker team. What
  survives from that layer is the mechanical part: `scripts/shorts_draft_gate.py` (shape, digits,
  emoji, mixed script, hook/story repeats) with guard `test_shorts_draft_gate.py`.
- **Quality = measured gates only** (K, 2026-11-21: Gemini ออกจากระบบตรวจแล้ว). No review
  ledger, no panel verdict, no auto-fix. A gate that can FAIL + a live measurement is the
  whole bar. **ak publishes on its own** (K, 2026-11-21: "ยกเลิกกฏรอ K อนุมัติอัพออกเลย
  อัพได้ตลอดเวลาเลย แล้วแต่ ak บริหาร") — guard `scripts/test_upload_autonomy.py`.
  There is no second opinion anywhere: ak decides, the gate decides, the counter proves.
- **Long clip → Short with a link (K, 2026-11-21):** `scripts/shorts_from_long.py` cuts a
  45-46 s vertical from a finished long clip (16:9 floats on its own blurred copy; Thai text
  burned through **libass** — this ffmpeg has no `drawtext`), gates it with `short_standard`,
  then `--upload` posts it public with the **long URL in the description** (a Short has no
  clickable link) and records it in `content/<ch>_shorts.json` + `upload_log.json`.
- **Content research → story spec (K, 2026-11-21):** `scripts/research_niche.py` measures the
  niche live (`search.list` + `videos.list`, 100 quota units per query) and our own uploads
  (`Analytics` avg view %), writing `docs/RESEARCH-<date>-niche.md`. Its numbers set the story
  rules: winners' **median length 85.7 min**, title = problem + promised time + outcome.
  A story ships as `content/standard/<ch>_story_NN.json` with `"kind": "story"` + `chapters`
  + `loop_note` (the 90-min version is `make_compilation.py --minutes 90`, no re-cut).
  Guard `scripts/test_story_specs.py` (schema, 120-400 lines, ≤80 chars/line, Thai-only
  narration, unique live title) — it feeds a broken copy through itself to prove it can FAIL.
- **Vision quality check (manual, NEVER gates CI):** `scripts/grade_video_vision.py` samples N
  frames across a finished file and asks Gemini for a 0-10 rubric score. It is non-deterministic
  (measured 2026-11-17: the same cut scored 9 then 5/10), so a human/agent reads it — no workflow
  calls it (guard `scripts/test_vision_grader.py` fails if a rail wires it in).
- **No reviewer in the loop (K, 2026-11-21):** *"Gemini ลบไปเลย ไม่ต้องใช้ระบบนี้มาตรวจแล้ว"* —
  the review ledger, its `docs/reviews/` evidence and the Gemini auto-fix are **deleted**.
  A gate that can FAIL + a live measurement is the bar; **ak publishes on its own**.
- **Not a place for truth:** a new file with a `b/c/d` suffix. Extend the dated file instead.

## 4) Conventions (K's rules, measured)

- **PCSEV** every problem: Problem → Cause → Solution → Execute → Verify (verify LIVE).
- Times to K: **Asia/Bangkok, 24h**. Reply in **Thai**. **ak decides alone** (K, 2026-11-28: the
  council/advisor layer is deleted) — a decision is ak's, and every number in it must come from a
  live call or a real output file, never from an outside model's opinion.
- A guard must be able to FAIL; never hardcode the set a guard sweeps; a generator that can
  drop a piece must FAIL.
- **A rail that cannot do its job must not report success** (measured 2026-11-18: the shared
  Data-API pool was spent every day, `link-shorts` ran the funnel as `... || true` and went
  GREEN while the funnel stayed unwired; `set-thumbnails --check` called an unreadable API
  "auto/other" and showed 12 live covers as unset). A spent quota is a **deferral (exit 2)**,
  an unreadable state is **unknown, not "not ours"**. Guard `scripts/test_no_silent_funnel.py`.
- **Archive, don't delete** (`scripts/legacy/`): keep history, cut noise. Delete only true duplicates.
- **Shorts quality is gated before upload** (`scripts/publish_shorts.py`): aspect/colour/thumbnail
  (`short_standard.py`, `test_short_standard.py`) and loudness (measured, not a fixed gain —
  `test_short_loudness.py`). A build that misses the standard is HELD, not uploaded.
- **The queue knows a clip's length before it is built** (`predicted_seconds` in
  `publish_shorts.py`, fitted on 241 published Shorts: `content/duration_calibration.json`,
  5.49 s + 0.0837 s/char, R²=0.956). Measured 2026-11-27 over 333 Shorts on both live channels,
  controlled for theme: the **>48 s bucket has a median of 8 lifetime views** against 142–201 at
  33–48 s, and the effect holds inside one theme (วิธี: 0.19 vs 7.17 views/day). So dharma and genx
  set `"prefer_short": True` and publish the short end of the pool first — a sort, not a gate, so
  a long clip still goes out when the short ones run out. Guard `test_prefer_short.py` (fails when
  the order is reversed; 11 dharma / 18 genx unpublished clips are predicted over 48 s).
  **Era-controlled (2026-11-28):** inside the last 21 days the gap is 1.9x pooled (14.69 vs 7.63 v/day),
  3.4x on dharma, **thin on genx (1.25x)** — the direction holds, the lifetime 8-vs-142 figure overstates it.
- **The daily cap counts every ledger key that belongs to a channel** (`_ledger_keys`: channel id
  *and* slug). Measured 2026-11-24: `publish_motion.py`/`remake_shorts.py` recorded under the slug,
  so `uploads_in_last_24h()` read 0 with three dharma uploads inside 24 h — another rail could
  push a channel past `DAILY_CAP`. Guard `test_publish_shorts_cap.py` fails if the slug is ignored.
- One project, one goal. A task that does not serve YPP is out of scope — say so, don't build it.

## 5) Archived (kept for history, no live references)

`scripts/legacy/pod_mail_login.py` (superseded by `pod_account_login.py`),
`scripts/legacy/backfill_short_links.py`, `scripts/legacy/gen_branding_art.py`,
`scripts/legacy/studio_drive.py` (the advisor probe was deleted with the panel, 2026-11-28).

---
_Last audited: 2026-11-18 (ak, whole-repo pass anchored to the yt938-2 goal)._
