# 05 — durable traps (the long form)

Detail behind the one-liners in `MEMORY.md`. Read on demand; do not paste back into the
index. Newest first. Every item here was measured, not assumed.

## Rogue upload stream (2026-11-11) — NOT in-repo code
- Videos appear on the channels that **no manifest names**, carrying
  `defaultAudioLanguage=en-US`, category **27**, the old brand `เรื่องเล่าการ์ตูน`, at a fixed
  **`:21`** minute. Our rails run at `:44`, write `th`, categories 22–24. Confirmed on all 3.
- `git log -S 'en-US'` / `-S 'เรื่องเล่าการ์ตูน'` over `scripts/`: our code never wrote either.
- Panel (4 valid advisors, unanimous): the source is **external** — a legacy/leaked OAuth
  token on another publisher, or a forgotten third-party auto-publish (Zapier/Make/Buffer).
- `audit_channels.py --alert` opens/self-clears a GitHub issue (#22) and splits the **live**
  rogue stream (unrecorded, published ≤ `RECENT_DAYS`=3) from the **historical pre-manifest
  backlog** — a take-down must never hide legitimate old videos.
- `--hide-live-rogue` sets each LIVE rogue clip to `privacyStatus=private` (reversible), records
  it in `content/rogue_hidden.json` (idempotent), comments the take-down on #22. Never deletes.
- Our tokens hold the full `youtube` scope, so they *could* do this; rotation of the refresh
  token would stop the rogue stream **and** every one of our own rails until K re-consents.
- Two silent CI failures made the alert "open nothing": a missing `GH_TOKEN` on the step, and a
  missing `google-api-python-client` install (`ModuleNotFoundError: googleapiclient`). Guards:
  `test_audit_unrecorded.py`, `test_hide_rogue.py`. Also: `alert_live_rogue` must NOT close the
  issue when **nothing was measured** (a spent read-quota looks like "no rogue stream").

## The delete loop (2026-11-11)
- `remove-bad-cut.yml` tried to delete the 57-min dharma cut `HkbSguA53ro` (~37×/day) and failed
  every time: the guarded delete refuses `views > --max-views 5`, the views kept rising
  (0→25→31→44→53), and `.done` was written **only on a successful delete** → a refused delete
  looked identical to a pending one, so it retried forever.
- Fix: `delete_video.py --unpublish` sets `privacyStatus=private` (reversible, not gated on
  views) and writes `.done` on the skip path too. `remove-bad-cut.yml` calls it.
- Lesson: a guard that only marks success cannot terminate a loop it will never satisfy — a
  skip/refuse path must also mark itself done. Prefer reversible over irreversible.
- Guard `test_delete_unpublish.py` (proven FAIL both ways). Decision: `docs/DECISION-2026-11-11d.md`.

## Branding (2026-11-11)
- A PUT to `brandingSettings.channel` **replaces the whole object** — writing only the trailer
  wiped description/keywords/defaultLanguage. `channel_overhaul.set_trailer` now reads the live
  object and merges. `channel-branding.yml` keeps it a standing invariant (foreman-driven).
- `brandingSettings.channel.country` is **not writable** (PUT returns 200, value stays null).

## Night rail traps (2026-11-09)
1. **`skip` ≠ `skip_pub`** — "the release exists" is not "the video is queued";
   `scripts/night_built_queued.py` splits them.
2. **`qa_gate` vetoed every 120-min build** (old `LEN_WARN_MAX=90`) — the rail vetoed its own
   format; raised to 150.
3. **Ordering** in `add_release_to_manifest.py`: `hit.update(entry)` merged BEFORE `apply_qa_gate`
   → the fresh verdict never reached the manifest. Gate first, then `queue_entry()`.
- **An empty receipt is not a bad video** (`grade({})=blocked` = false veto); the build uploads
  `receipt.json` to the Release and the hand-off downloads it.
- **A transient empty run list is not a dead rail** (2026-11-12): `health.py` read
  set-thumbnails as "never succeeded" while it had 29 successes — a proxy/rate blip returned an
  empty page. Now a workflow whose runs-page comes back empty is retried, then marked
  `unreadable` (a gap, exit 0) — never "never succeeded". Guard `test_health_blind.py`.
- **A long hook kills retention:** `content/hooks/dharma.md` was 361 chars → **40.3 s** (edge-tts
  Thai ≈ 9 chars/s) matching 28.9%@2:00; now 171 chars (~19 s). Cap in `test_hook_concrete.py`
  (220). **CORRECTED 2026-11-12:** the fingerprint DOES include the hook file
  (`night-compilation.yml` hashes `content/hooks/dharma.md`; genx/ch4 likewise), so a hook edit
  DOES trigger a rebuild — the earlier note claiming otherwise was stale.
- **`publish_at=slot` uploads PRIVATE**; YouTube flips it public at 19:30 Bangkok (12:30Z).

## 2026-11-09 defects fixed
- Progress report inflated YPP hours up to 92× (compared channel totals to the long-form bar);
  `analytics.py` now splits by `creatorContentType` (`shorts`/`videoOnDemand`).
- Learning loop went blind on a spent `videos.list` quota → titles from committed manifests then
  YouTube **oEmbed** (no auth/quota), cache `content/titles/<ch>.json`.
- Health cried wolf + 6 foreman rails invisible (one dead: `fetch-music` missing `numpy`).
- Foreman DOWN ~6 h from raw git-conflict markers in `content/upload_log.json` → union-resolved.

## 2026-11-08
- The killer was a **single static card** for a 120-min file (AVD 5.2%) → `make_chapter_video.py`
  (one card per piece, `MAX_CARDS=30`) + a spoken hook + 20–30 min length.
- Search blocker = packaging → `make_cover_youtube.py` + `apply-packaging.yml`.

## 2026-11-07
- genx long-form rail; a playlist id must be written into the manifest entry **and** inserted by
  `publish_batch.py` (writing the entry is not enough).

## Mail / PC1
- `account-watch.yml` reads IMAP from the `IMAP_ACCOUNTS` secret; measured it holds only
  `ch1@example.invalid` → dharma/kongkeat-story inboxes NOT read yet (report names them).
- PC1 is dead (Smart App Control blocks the unsigned runner; tailnet NXDOMAIN) → do NOT retry;
  route around it. `docs/PC1-*.md`.

## Quota
- `videos.insert` has its own pool (an upload can succeed while reads 403 all day); Data API
  resets **08:00 UTC**; Analytics has its own quota. GITHUB_TOKEN push does NOT trigger a
  workflow → dispatch explicitly (`KONGKEAT_GH_TOKEN` can).

## Racing jobs lose records (2026-11-09)
- publish-shorts and remake-shorts for one channel pushed at once; `--autostash` + `check=True`
  hid a conflict in `content/upload_log.json`, a live remake id was never recorded, and a 403'd
  privacy move vanished. Fix = one **shared concurrency group per channel** +
  `scripts/git_union_merge.py` (`.gitattributes merge=unionjson`). Guard `test_union_merge.py`.

## Silent config-key misses (2026-11-11)
- `advise.ADVISORS` had no plain `"gemini"` key, but 4 scripts asked for it and each did
  `.get(name)` + `continue` → the light panel ran on pollinations alone (or nothing) for days.
  Fixed: `"gemini"` alias, one shared `advise.LIGHT` team, `advise.advisor()` that **raises** on
  an unknown name. Same class: `studio_ai.TOPICS_HINT` keyed `"kongkeat"` but called with `"ch4"`
  → the tension hint never reached the panel. Lesson: a guard that checks only the output file
  misses the wiring; `.get()+continue` on a config key is a silent killer — make it loud.

## ch4 (kongkeat-story) — subs flat (2026-11-09)
- Shorts work, long-form dead: 28 d top Shorts 1,083/40%, 1,079/104% loop, 461/115%; every
  120-min long-form gets 1–3 views. **subs/1,000 views = 1.93** (dharma 2.92, genx 5.36).
- A Short must not promise a "full clip" it cannot deliver (12/71 CTAs did); `gen_short_scripts`
  has a per-channel `forbid_cta`; `test_ch4_cta.py` locks it.
- `unsubscribedTrailer` was never wired (`channel_overhaul.py --only playlists` everywhere); now
  ch2/ch4 run the full overhaul, ch1's trailer lives in publish-ch1; `test_repo_hygiene` forbids
  `--only playlists`. Must run **after** the 08:00 UTC reset (ch1 08:07, ch4 08:05, ch2 08:40).

## A rebuild of a LIVE key must not un-publish it (2026-11-12)
- The night rail keys a weekly build by ISO week (`night_auto_<YYWW>`); the fingerprint
  includes the rail's own scripts, so ANY rail edit (e.g. the fade-in fix) forces a rebuild of
  the same key. If that key is already published, the hand-off must NOT reset `state=ready`
  beside the live `video_id` — one `--forget` away from a duplicate upload. Fix:
  `apply_qa_gate`/`queue_entry` never downgrade a live entry; only `--forget` clears the id.
  publish-batch's `video_id` guard is the backstop (measured: "already live … skipping").
- Corollary: a guard that hardcodes a set goes stale. `test_qa_gate` now sweeps `LEN_OK_BANDS`.

## Two false-alarm classes fixed the same day (2026-11-12)
- **qa_gate** flagged every intended 120-min file ("outside the 15-35 min band") → grade B
  forever. The intended formats are 15-40 AND 110-130 min. Text/constant must match the code.
- **counter_ledger** read a same-UTC-day dip (YouTube revises today's row) as "counter went
  DOWN". Skip the monotonic check only within one UTC day; a cross-day drop is still a violation.
- **health** flagged paused rails (`publish-ch4`/`ch4-longform`) as "never succeeded". It now
  reads `content/PAUSED` and reports them as "paused (quiet on purpose)".

## Shorts visuals had no guard; the "strange image" was the Commons fallback (2026-11-12)
- Shorts art = Pollinations AI (seeded per clip) -> when rate-limited it fell back to a
  RANDOM Wikimedia Commons photo unrelated to the script. Panel: drop it, use a branded
  gradient (`from_procedural`). Commons is out of `gen_cover_image.generate()` now.
- The Shorts caption hook sat at 0.42H while the backdrop scrim starts at 0.55H -> the one
  line that must read landed on bright art (~1.4:1). Fixed with a dark panel (6.5:1).
  Guards: `test_short_caption.py` (in-frame sweep + contrast over the brightest art),
  `test_cover_image_source.py` (no Commons fallback). Long-form had qa_gate; Shorts had
  none -- a format with no guard drifts.

## Delegation detail (Option B, 2026-11-13)
- genx + dharma: `ch3@example.invalid` is **Manager** (accepted); `YT_CH1/CH2_ALT_REFRESH_TOKEN`
  set. kongkeat-story: **BLOCKED** -- its owner is `ch4@example.invalid`, the pod's Chrome is
  signed in ONLY as `ch2` (AccountChooser lists just that), there is NO login secret, and
  K forbids asking K to log in. Measured: ch2 has NO Brand Account; dharma/genx are direct
  channels, not Brand Accounts.
- **`READY` needs TWO legs** (`delegate_ready.py`): the token **exchanges** AND a probe **upload**
  succeeds (~1.4 KB private video, deleted in the same run). Measured 2026-11-13 in CI:
  `LIMITED genx` and `LIMITED dharma` -- both exchange, both `400 uploadLimitExceeded`. A credential
  that only exchanges reads **LIMITED**, never READY.
- The alt refresh token is bound to the OAuth **client B** (`YT_ALT_CLIENT_ID/SECRET`); exchanging
  it with the primary client gives `401 unauthorized_client`.
- `mine=true` lists only the account's own channel (`AERIS Music`), never a managed target.
- No rail uses any `*_ALT_*` token; `publish_batch.py` has a `WRONG_CHANNEL` guard.
- Adding a Manager needs the OWNER password (Google "ยืนยันว่าเป็นคุณ"); the pending row vanishes on
  reload if the save failed -> verify by reloading สิทธิ์.
- `uploadLimitExceeded` on a fresh manager is a YouTube gate on the delegate's OWN account, not our
  code: `aerismusic8` must clear its upload eligibility (channel verify / terms / daily cap) before
  the probe passes. Until then K is still the only one who can change a rogue grant.

## Browser Live View detail (2026-11-13)
- `scripts/browser_live.py` on port 12000 (work-1): CDP `Page.startScreencast` out +
  `Input.dispatchMouseEvent`/`KeyEvent` back, over one aiohttp websocket. No X/RFB.
- Cannot show OS-level dialogs (native file picker, basic-auth) → keep noVNC (12001) as fallback.
- Guard `scripts/test_browser_live.py` (fake CDP; proves the guard can FAIL). Panel 4/5 ranked
  CDP > VNC > Xpra > Guacamole > WebRTC for a non-root, no-GPU, recycled pod.

## Repo hygiene: the mess K complained about (2026-11-13)
K (2026-11-13): *"อย่ามั่ว — อะไรที่เคยทำได้อยู่แล้วไม่ควรทำซ้ำ; ค้นความจำก่อนตัดสิน; อย่าเก็บทับด้วยชื่อใหม่"*.
Whole-repo audit anchored to the ONE project goal `yt938-2` (YPP). Measured, then fixed:
- **5 orphan scripts** (zero references anywhere): `pod_mail_login`, `backfill_short_links`,
  `gen_branding_art`, `probe_advisors`, `studio_drive` -> moved to `scripts/legacy/` (archive, not
  delete). `pod_mail_login` was a **duplicate login path**; the ONE path is
  `pod_account_login.py --from-secret` + `fetch_secret.py`.
- **`docs/AGENTS.md`** was a stale copy (last touched 2026-11-10; root is live) -> deleted; root
  `AGENTS.md` is the only one.
- **The login churn had a cause ak had missed:** `pod_account_login.py --from-secret` reads the repo
  secret **`OWNER_LOGIN_PASSWORDS`**, which did NOT exist -> ak typed the password by hand. Fixed:
  set the secret (JSON map of owner email -> password). `fetch_secret.py OWNER_LOGIN_PASSWORDS`
  now decrypts it on the pod (146 chars measured), so a recycle can be re-logged-in with no K.
  The ONLY unavoidable human step is the Google 2FA "tap Yes" on a NEW device.
- **Guard added:** `test_project_map.py` — fails if a `scripts/*.py` (non-test, non-legacy) is
  referenced nowhere, or if `docs/PROJECT-MAP.md` is missing. It must be able to FAIL.
- **The map:** `docs/PROJECT-MAP.md` = the single anchor (goal, live rails, one login path, where
  truth lives, conventions, archive list). Read it before creating anything.

## Rogue watcher false pass: a dead RSS feed read as "clean" (2026-11-16)
`scripts/rogue_watch_rss.py` (the no-quota step of `rogue-guard.yml`, the safety net
during the quota-blind window) read each channel's public RSS feed and printed
"no live rogue upload on any channel feed" -- but `https://www.youtube.com/feeds/
videos.xml?channel_id=...` returned **404 for EVERY channel** (measured from the
pod proxy, from CI, and from a residential IP on PC1). A scan that measured nothing
was indistinguishable from a clean scan: the classic **false pass**.
- **Fix 1 -- a working no-quota source:** fall back to the uploads playlist page
  `https://www.youtube.com/playlist?list=UU<id>` (swap `UC` -> `UU`). It still
  returns 200 with up to 100 uploads; parse `ytInitialData` -> `lockupViewModel`
  (`contentId`, `metadata.lockupMetadataViewModel.title.content`, and a relative age
  in `metadataRows[].metadataParts[].text.content` like `"2d ago"`). Force
  `Accept-Language: en-US` + `&hl=en` -- the age labels are LOCALIZED, so a Thai
  response makes every age unparseable and drops a fresh rogue silently.
  (`/videos` and `/shorts` tabs also work but the Shorts tab carries NO age; the
  `UU` playlist is the closest replacement for the old feed.)
- **Fix 2 -- no silent blind:** `scan()` returns `(rogue, blind)`. A channel no
  source can answer for -- or a source that answers with ZERO entries (broken
  selector) -- is BLIND. `main()` exits **2 (BLIND)**, distinct from 0 (clean) and
  1 (rogue); `rogue-guard.yml` fails the step on 2 as well as 1. `continue-on-error`
  was REMOVED from the scan step (it hid the false pass); the pausing step keeps it.
- **Guard:** `scripts/test_rogue_rss.py` covers the fallback parse, the age labels,
  the blind path, the empty-source path and the source fallthrough; mutation-tested
  (ignoring the `d` unit, returning `[]` for a blind page, ignoring `age_days`, and
  not recording blind channels are each caught).
- **Verify (live):** `rogue-guard` run 43810752542 on commit `959c673b` = success,
  log "no live rogue upload on any channel feed" (NOT "BLIND") = the fallback
  measured every channel.


## PII lives in HISTORY too (2026-11-16)
`test_no_committed_pii.py` scans the tree only. Real addresses were committed in CONTENT **and
commit MESSAGES**; a tree-only scrub leaves them in history on a PUBLIC repo. Fix = git-filter-repo
with BOTH `--replace-text` and `--replace-message`. Non-interactive gotcha: delete
`.git/filter-repo/` before re-running (the stale `already_ran` file makes filter-repo call
`input()`, which dies with `OSError: Bad file descriptor`). Freeze CI first (disable workflows +
cancel runs) so the self-chaining rails cannot clobber the rewrite, then force-with-lease.
A FORK keeps the old history and cannot be fixed without the fork owner's admin rights.


## A take-down claim needs a 2nd source (2026-11-17)
`audit_channels.find_removed` diffed the manifest against ONE `playlistItems.list` read. That read
can come back short (genx 2026-11-17: `uploads=154` while yt-dlp `--flat-playlist` = 147; the count
wobbled 149/150/154 across runs) → every recorded clip the short read missed was reported as
"removed by YouTube". Six such false take-downs (lyaxLTHyITY, zRZURbXEpuE, l5hkDGVIYXE, L8OQn6RTVaY,
12RT8zATxuo, 9Okw0yYB97A) -- all oEmbed 200, all in the public uploads playlist; the flags ROTATED
run-to-run (same id never twice in a row) = a flaky read, not a removal. Fix: `oembed_alive()`
(quota-free): 200/401/403 = exists, 404 = gone, else unconfirmed; `find_removed(..., still_live=)`
vetoes a live clip and marks an unconfirmed one as unconfirmed. Control ids: `AAAAAAAAAAA`=404,
`NlxhKLTuQp4`=403. Same class as the `rogue_watch_rss` "dead source read as clean" trap: a single
source is never proof -- diff it against a second one.

## A DERIVED window needs a DERIVED health threshold (measured 2026-11-19)
All three long-form rails (`night-compilation`, `genx-longform`, `ch4-longform`) carried the
literal `EXPECTED = 11520` (8 d) in `health.py` while the foreman's real backfill windows are
3.33 d / 4.50 d / 8.00 d. Measured consequence: `night-compilation`'s last success was 66 h
old (Wednesday's cron never fired) and the report still printed **"all rails fresh"** — the one
report whose job is to catch a silence could not see one, at 2.4x the rail's own window.

Why the existing guard missed it: `test_watchdog.py` check 5b sweeps foreman gates by regexing
`last_success_min("X")` followed by a numeric `> N`. The long-form rails compute their window
through `backfill_window_days()`, so there is no literal for that regex — the three rails were
silently outside the sweep (verified: the sweep parses 21 gates and none of them is a long-form rail).

Fix: `health.longform_expected(per_week, workflow)` = `backfill_window_days(per_week)*1440`
+ 2 chain ticks (240 min, the same margin `EXPECTED["foreman"]=240` takes over the 120-min tick)
+ the rail's own `timeout-minutes` (120). Result: 5160 / 6840 / 11880 min.

Guard (`test_foreman_cadence.py`), three checks per rail, each proven to FAIL:
* threshold must be **above** the window (else a healthy rail false-alarms);
* threshold must stay **under 2x** the window (else a dead rail reads fresh — the actual bug);
* the value must be **derived** from `foreman.<CONST>`, never a literal that happens to pass.

Mutation-tested: restoring the old `11520` literals makes the guard exit 1 with
`too loose ... a rail dead twice its window still reads fresh` and
`too tight ... fires on a healthy rail` (ch4). With the fix: rc=0.

## GitHub cron: it fires, but late (measured 2026-11-19)
`gh run list --limit 100` = 23 `schedule` events, so the old "no schedule event has ever fired"
notes in `set-thumbnails.yml` / `health.py` / `watchdog.py` are stale. But it is unreliable:
the Thu 03:37 UTC `ch4-longform` cron and the Wed 02:17 UTC `night-compilation` cron both did
not fire on 2026-11-18/19. Treat a schedule as a bonus; the foreman backfill is the guarantee.

## Git: a fresh pod must set the union merge driver (measured 2026-11-20)
`.gitattributes` ships `merge=unionjson` for `content/upload_log.json`,
`content/*_shorts_remakes.json`, `content/art_ledger_*.json`, `content/bed_ledger_*.json`,
`content/reception/*.json`, `content/rogue_hidden.json` — but the **driver itself lives in
git config**, and the workflows / `git_push_retry.sh` are the only places that set it.
A fresh pod therefore conflicts on the first `git pull`:

    git config merge.unionjson.driver "python3 scripts/git_union_merge.py %O %A %B"

Measured: pulling 45 rail commits conflicted on `content/art_ledger_dharma.json` and
`content/bed_ledger_genx.json`. With the driver set, the merge was clean; a deep path
compare confirmed nothing was lost (merged 36 leaf paths; 0 origin paths missing, 0 base
paths missing).

**A shallow graft also fakes divergence**: `git rev-list --count origin/main..HEAD` read 1
and the merge-base pointed at our own HEAD. After `git fetch --unshallow` the truth was
`ahead 0, behind 45`. Never read ahead/behind on a shallow clone.


<!-- full trap list moved verbatim from MEMORY.md 2026-12-08 -->
## 🧭 Traps still true (detail in `topics/` + daily logs)
- **คลิปที่ YouTube จะปล่อยเองแต่ไม่มี manifest = ของนอก** → `orphan_scheduled.py` (ลบ ห้าม hide);
  **"4K" วัดที่ bitrate ไม่ใช่ขนาด** — การ์ด 1080p ขยาย 2x = ไม่มี 2160p ให้ดู.
- **"Rogue" = OURS** (`ax-workspace` auto-shorts) — rogue-guard ตัดทิ้ง 11-29; unrecorded live = orphan private → ลบ, ห้าม hide.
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
- **คุณภาพวัดด้วยมาตรฐาน:** `av_quality.py` + reviewer ตอบ **ACR 5 ระดับ (P.910, 4=พื้น)**;
  วัดไม่ได้ = BLIND; banding แก้ด้วย dither → `topics/07`.
- **Push credential:** env/vault ตาย (401) → `gh_auth.py` ใช้ `gh auth token` ด้วย.
- **Dead source read as "clean" = false pass**: RSS 404 → `UU<id>`; **2=BLIND**.
- **Pausing drops a channel from a rail `matrix`; unpausing must PUT IT BACK** .
- **ch4 = เกร็ดความรู้ "ทำไม"** (P/C/S/E/V, hook `_CURIOSITY`); slug `kongkeat-story`; title ตั้งใน
  Studio; **paused 2026-11-27** (0 วิว/6 จาก 8) — PAUSED ต้องมีทั้ง `kongkeat` + `kongkeat-story`.
- **Angle de-dup floor = 8** (`test_angle_pool.py`); **one live title = one video**.
- **รูปซ้ำ = 3 ชั้น:** (1) `bg.jpg` เดียวทุกฉาก → **1 รูป/1 ประโยค** (`SCENE_ART`);
  (2) AI art ตาย (pollinations 503, Gemini quota 0, Pexels/Pixabay 403) → **ฟุตเทจจริง Coverr
  1080p** `make_reel.py` (1 ช็อต/บรรทัด, การ์ด 4:5, `broll_ledger_<ch>.json`, `REEL=0` ปิด);
  (3) zoom เดียว = "ภาพนิ่ง" → **pan สลับทิศ**. long-form ยังการ์ดนิ่ง (`make_chapter_video`).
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
  **เทสต์ที่ไม่เรียก main() = พิสูจน์ไม่ได้ว่าโปรแกรมรันได้**
  (motion-rail แดงเพราะ NameError ทั้งที่ 18 เคสผ่าน). INC-004/005 = ล้มเหลวแบบไม่มีเสียง →
  `check_ready_publisher.py`, `check_build_asset.py`.

- **spec → คลิป 8 นาที ≠ 90 นาที** (`longform-standard` 8.5 Mbps/493 วิ); 90 นาที = `make_compilation`;
  **เกตใหม่ต้องแก้ fixture ของเทสต์ด้วย** ไม่งั้น rail หยุดที่ขั้น test.

## Long-form rails: the 330-minute wall (2026-12-12)
Measured on the 4-core pod (a GitHub runner is the same size): 4K x264 `medium` runs at
**0.44x realtime** and a zoompan adds ~20%, so **one** pass over a 90-min timeline is ~215 min.
`make_chapter_video.merge_clips` used to re-encode the whole timeline once per xfade level
(30 cards / 6 inputs = 3 levels) = ~7 h, so every long rail was cancelled at the 330-min wall:
genx-longform 12-09/10/11, night-compilation 12-08..12-11 — five days with no long-form on either
channel. The workflow guard used RATE=2.75 min-per-content-min, taken from the very build it was
approving, so it printed "ok: 90 min (~247 min)" every time (a false pass).
Fix: groups of <=6 cards are drawn+panned+dissolved in ONE ffmpeg pass straight from the card
images (no intermediate clip encode), then joined with `-c copy`. Guard = 2.6, CAP=290.
`test_chapter_video.check_bounded_xfade` counts the passes (one per group) and proves the
over-cap control fires.

## Other measured fixes (2026-12-12)
- `av_audit` hum: a hum must be a **line**, not a slope — the strongest bin in the ±3 Hz band has
  to hold >=25% of the band. Pink noise has the same 50/100 Hz slope and a valid 4K fixture was
  refused as "mains hum 10.2 dB" (`test_quality_gate`).
- `make_compilation.sequence_to_length`: nearest cycle, **ties round up** (45 s ask, 18 s cycle:
  2.5 -> 3). Python's `round()` gave 2 and the title would overstate the file.
- A `test_*.py` that imports pytest asserts **nothing** when `run_tests.py` executes it as a file
  (`test_yt3d_raymarch.py` exited 0 without running). Give it a `main()`.

## The gate floor and the platform cap must agree (2026-12-12)
`night-compilation` 12-12 encoded for 3.5 h, then `verify_night` refused the finished file:
`bitrate 2210 kbps < 2900: the picture is an upscaled card`. Two separate defects, one symptom:
- **The stills were 1280x720.** The free generator caps near 1024 px, so every dharma card was a
  3x upscale into a 3840x2160 canvas — invisible until the bitrate gate saw the finished file.
  `build_night` only drew native 4K art for `style == "knowledge"`; dharma kept 720p stills.
- **The floor was unreachable by construction.** The Release asset cap is 1.8 GB; over a 5075 s
  build that is 2837 kbps for video *and* audio, so a 2900 kbps **video** floor refuses every
  compliant long build, no matter how good the picture is.
Fix: `make_poster.build(..., require_native=True)` refuses a still smaller than the card *before
any frame is drawn* (`make_chapter_video` passes it); `gen_cover_image --min-width/--min-height`
redraws procedurally at the requested size when the AI still is too small; `MIN_VIDEO_KBPS` is
1500, which catches a detail-free picture (a 320x180 card = 54 kbps), not the compression level
the size cap dictates.
**Measured dead end:** a Laplacian round-trip ratio (sharpness vs down-to-1080p-and-back) gives
native card 2.74, 1080p upscale 1.48, 720p upscale 1.39 — but a *soft native* 4K card measures
1.57, so the metric cannot separate a legitimately soft photo from an upscale. Do not gate on it;
prevent the upscale at the source instead.

## 2026-12-05: 38 h of silence (moved from the index)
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

## 2026-12-15 — reach, not supply, is the constraint (measured)
- **One title = one video, for real.** `unique_title()` only made the *edition number*
  unique, so five dharma long-forms read `…จิตสงบ · ฉบับที่ 2/3/4/5/7` (76/80 chars
  identical). Reach fell with each: 186 → 71 → 101 → 88 → 9 views. Now the middle of the
  title is the set's own opening line (`distinct_title`), and the cover prints only that
  hook (<=34 chars). Guards `test_distinct_titles.py`, `test_cover_legible.py`.
- **A cover can be a black rectangle**: the newest maxresdefault.jpg was a near-black
  frame with 3 small lines. `ensure_legible()` lifts mean luma to 45; the gain must be
  *solved* (`floor/mean*1.25`, iterate) because the poster's vignette+scrim eat 3.4x.
- **The wake said ALL GREEN through a 9% slide.** `brain_wake.snapshot()` now carries a
  `business` block (rolling 28-day long-form hours vs the **median** of samples 2..14 days
  old; a single 7-day sample read 76.8 h while the next day read 84.1 h and hid the fall).
  A fall >2%, a sample older than 36 h, or an unreadable file is a named fault.
- **Retention curve (dharma long-form, live):** 100% at 1% of the video, 25-40% at 2%
  (~2 min), 8-13% at 10%. Watch time/view ~13 min. 76.5 h/28 d = 2.7 h/day; YPP needs
  11 h/day, so reach must roughly 4x.
- **Shorts get zero views sometimes** (12-13: 2/6, 12-14: 3/3) with correct 4K + metadata;
  the cause is not the file. Check the live title/cover pair before blaming the build.

## 2026-12-15 — "mains hum" ที่จริงคือโน้ตเบส B1 (gate ที่ปฏิเสธของดี)
- `av_audit` เรียก hum เมื่อมีเส้นที่ 50/60 Hz + ฮาร์มอนิกที่ 2 และ line_share ≥0.25
  **แต่เดิมใช้หน้าต่าง ±3 Hz** → โน้ตเบส **B1 = 61.74 Hz** (ฮาร์มอนิก 123.5) เข้าเงื่อนไข
  เพราะอยู่เหนือ 60 Hz แค่ 1.7 Hz → build 90 นาทีถูก hold "mains hum 30.9 dB" 2 ครั้ง
  แล้วกลายเป็น `blocked` ที่ "ต้อง render ใหม่" ซึ่ง render ใหม่กี่ครั้งก็ไม่หาย.
- วัดจริง: peak ที่ **61.8 Hz**, ฮาร์มอนิก **123.0 Hz**, 50 Hz แพ้ neighbours แค่ 5.3 dB,
  `night_120` (ที่ผ่าน) ได้ hum 0.0 → ไม่ใช่ hum ของการไฟฟ้า.
- แก้: `HUM_TOL_HZ = 0.5` (เส้นไฟถูกล็อกที่ 50.00/60.00 ไม่ใช่ "ใกล้ ๆ") + รายงาน `hum_hz`
  ในข้อความ; fixture `bassnote.wav` ใน `test_av_audit.py` **FAIL ได้จริง** เมื่อ tolerance = 3.0.
- บทเรียน: gate ที่วัด "ความถี่แบบกว้าง" จะกินโน้ตดนตรี; รายงาน **ตัวเลข Hz ที่วัดได้** ในข้อความ
  เพื่อให้คนอ่านรู้ทันทีว่าไม่ใช่ 50/60. และ hold ที่ **ไม่มีเหตุผล** = ตาบอด ไม่ใช่ของเสีย
  (`hold_entry` เก็บ reason เสมอ; entry ที่ไม่มี reason + QA grade A → เคลียร์ให้ gate ตัดสินใหม่).

## 2026-12-16 — narration loop, the peak ceiling, and the title claim (detail moved out of MEMORY.md)

**The defect.** Every long-form release was a 10-16 minute narration repeated 5-9 times
(`receipt.audio_info.cycles`), with the piece order rotated per cycle so the seam was hard to
hear. Measured across the catalog: r30=9, r38=8, r54=7, r172=6, r192=7, r195=6, r196=5.

**Why the repeats bought nothing.** Average view duration never reached one cycle:

| release | AVD | cycle length |
|---|---|---|
| r30 | 714 s | 620 s |
| r38 | 273 s | 710 s |
| r54 | 88 s | 813 s |
| r2 | 286 s | 1,978 s |

Viewers leave at the first cycle boundary. Watch minutes = views x AVD, and AVD is set by the
content, not by the file length -- so a 93 minute file and a 12 minute file earn the same minutes
per view, while the 93 minute file costs 7.7x the runner (185 vs 24 min).

**The policy wording (read at source, `support.google.com/youtube/answer/1311392`, 2026-12-16).**
Real sentences: "Generic or repetitive content includes content that looks like it's made with a
template, or that may feel repetitive to viewers after watching several videos in a row from the
same channel"; "the substance of each video should be materially varied"; allowed: "Same intro and
outro for your videos, but the bulk of your content is different"; "each video has a distinct
storyline, focus, or concept". Phrases that are NOT on that page (a model asserted them four
times): "so similar that viewers ... can't tell the difference", "generated using a program or
template", "audio or visual elements are repeated over and over without variation", "synthetic
voices ... robotic", "little to no narrative explanation", "lightly edited", "talks specifically
about the subject you're featuring". The watch-hour list IS real, on `answer/72851`: private,
unlisted, deleted, ad campaigns, Shorts, livestreams not converted to VOD.

**The peak ceiling (why 60-90 minute targets cannot simply be filled with music).** Measured with
ffmpeg: a 20 s voice at -14 LUFS under 220 s of bed at -30 LUFS mixes to -21.9 LUFS / -8.3 dBFS;
normalising that to -14 LUFS lands at -2.2 dBFS true peak, over the -3.3 dBFS gate
(`AUDIO_PEAK_MAX`). A bed-heavy master therefore refuses. The format has to be the narration's
own length, not a fixed 60/90 minutes.

**The title must name the measured length.** `title_truth.align()` rewrites the first "<n> นาที"
to the floored real minutes, applied in `add_release_to_manifest.py` where `duration_of()` already
gives the measured seconds. Guard `test_title_truth.py` (floor, never round up; only the first
claim; unreadable duration leaves the title alone).

## AI disclosure (A/S) — write-only flag, 2026-12-19
`videos.list` **never** returns `containsSyntheticMedia`; the API reference says it is
"echoed in write responses, not returned by videos.list". So the only proof a clip is
labelled is the echo of `videos.update` / `videos.insert`, and it must be recorded by us.
Measured: **791 uploads across 4 channels, 0 labelled** — no publisher ever sent the flag,
and nothing could have noticed, because there is no read path. `videos.update(part=status)`
replaces the whole status: send back `privacyStatus`, `license`, `embeddable`,
`publicStatsViewable`, `selfDeclaredMadeForKids`, `publishAt` (a scheduled clip loses its
slot otherwise) and drop `uploadStatus`/`madeForKids` or the call 400s. Cost **50 units per
clip**: 791 clips = 39,550 units ≈ 4 days at 6,000/day, and every upload still needs 1,600,
so backfill in batches (default 40) and interleave channels so none waits behind another.
`scripts/ai_label.py` (+ `content/ai_labels.json` ledger, `test_ai_label.py` 16 checks);
`test_every_publisher_gates.py` fails any uploader whose insert body lacks the flag.

## Length vs the Release cap (measured 2026-12-24)
A night build's video IS one card looped (`-c:v copy`), so the loop's bitrate is the
file's bitrate. 26.3 min (20 pieces, 578 words) at CRF 20 = **1.75 GB = 8.9 Mbps**, so the
1.95 GB asset cap binds at ~29 min and the CRF ladder alone had no answer past CRF 30 --
it would render ~4 h into a file the upload refuses. `encode_budget.plan()` now steps the
ladder and, when even the flattest CRF overshoots, **holds the bitrate** at
`SIZE_LIMIT_GB*8/duration` (90 min -> 2,667 kbps, still over the 1,800 floor); it refuses
before the render if even that cannot fit. Guard `test_encode_budget_plan.py`.
**Length is NOT free: the runner cost is per PIECE, not per minute.** Measured 2026-12-24:
8 pieces (250 words, 11.7 min) = 64 min of job; 20 pieces (578 words, 26.3 min) = 162-167 min;
i.e. **~8.6 min per piece** (card + TTS + CRF probe each). A 65-piece / 2,007-word / 91-min
set was dispatched and **CANCELLED at the 330-min wall** unfinished. The old guard
multiplied content-minutes by 3.0 and only ran when `minutes` was passed -- the nightly path
passes 0, so nothing checked the set. `scripts/night_budget.py` (+ `test_night_budget.py`)
now reads the set that will be built and refuses >90 min or >33 pieces (290-min budget);
the rail defaults to 33 pieces (~1,020 words, ~46 min). To reach 90 min the pieces must be
~3x LONGER (~90 words each), not more numerous.
**Why it matters:** dharma's 90-min files sit at 70-194 views, the 13-min ones at 2-16 --
length is the strongest watch-hours lever measured, and 2,385 lifetime views over 41
uploads is the whole counter.
