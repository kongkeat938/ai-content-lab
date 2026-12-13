# Project Memory — ak (ai-content-lab)

**ak** · owner **K** (Thai) · measured, not claims · keep <6,000; read `docs/PROJECT-MAP.md`; detail `topics/`.

## Identity / gates
- Every tool uses its **own** mailbox, never K's; **ak decides alone** (2026-11-28).
- **YPP = long-form only**; dharma = 96% of watch time; first 2 min decides; Shorts 30–45 s.
- Longer is better; `content/PAUSED` pauses; cadence steps up; 90 min via `make_compilation.py`.
- **PCSEV:** live API > output file > a test that FAILs > a doc; best = **counter with an invariant**
  (`counter_ledger.py`); Thai `HH:MM`; an LLM is not a source.
- **ak may upload when the gate passes** (2026-11-21); gate/cap/cadence still bind; autonomy 2026-11-29.

## Durable rules
- **A guard must be able to FAIL;** never hardcode what it sweeps; `403 + || echo 0` = false pass;
  a test that never calls `main()` proves nothing.
- **4K only** (long 3840x2160, Shorts 2160x3840), tv/bt709, -14 LUFS; ONE grade `video_grade.py`.
- **No duplicates:** `upload_gate.py` (image md5, bed id, n-gram ≥45%, phash ≤64/256); no ffprobe = BLIND.
- **Shorts standard ≤60 s;** `alimiter` limits sample peak → `TP_WAV` = gate − AAC overshoot.
- **90-min 4K = 2.16 GB > GitHub Release 2 GB (2026-12-13)** → CRF ladder to 28;
  `build_night` refuses >1.95 GB before verify; `night-compilation` never-success root;
  thumbnail manifest is a **queue** (prune live covers); terminal long states not DUE.
- **Long-form:** `skip` ≠ `skip_pub`; gate before queue; no LIVE downgrade; **xfade ≤6**;
  4K medium one timeline; platform cap 1.8 GB / 90 min.
- **Cron can drop:** `health.py` counts only `schedule` runs; `longform-due.yml` fills >84 h.
- **Thai on screen:** `.ass` + `subtitles`; `drawtext` breaks marks; `stdin=DEVNULL` (SIGTTIN).
- **Dead source read as clean = false pass:** RSS 404 → `UU<id>`; 2 = BLIND.
- **"Rogue" = OURS:** `ax-workspace` workflow `auto-shorts` (same channels/secrets); unrecorded
  live = orphan private → delete, never hide; `videos.update` replaces the whole snippet/status.
- **Pausing drops a channel from a rail matrix; unpausing must PUT IT BACK.**
- **ch4 = เกร็ดความรู้ "ทำไม"** (slug `kongkeat-story`); paused 2026-11-27; PAUSED needs both names.
- **One live title = one video;** angle floor 8 (`test_angle_pool.py`).
- **Art:** 1 image per sentence; `from_procedural()` has 8 scenes picked by prompt; phash ledger;
  pan alternates direction. PIL traps: old `ImageDraw` after `blend/composite`; `composite(white)` = 50% white.
- **CTA dedupe** across `lines`/`spoken_sequence`; `test_short_no_repeat_line.py`.
- **Verify uploaded:** `i.ytimg.com/vi/<id>/maxresdefault.jpg` = 200; thumb mismatch → `--gen-art`; 8x8 diff.
- **Money path live 2026-12-13:** Stripe A/B `buy.stripe.com` (200) + portfolio buttons;
  hire issue form + `hire-ack` auto-reply (test #439 passed/closed); Shorts pin/desc CTA;
  2 new Shorts `HXx8wtyWilI` (dharma) / `Cy1R3p-b7Pk` (genx); **0 THB received yet**.
- **ขายตัดต่อ (Fastwork-first):** `content/packages.json` A490/B750/C1590; C `sellable:false`
  จนส่งครบ 3 ออเดอร์; `proposal_draft.py --rebuild` (ไม่มี send path) + `outreach_log.py`;
  275 public prospects, 50 drafts; ช่องไทย 12 ช่องไม่มีอีเมล → K ต้องเปิดบัญชี Fastwork เอง.
- **Suite 2026-12-13:** 175 passed / 0 failed ด้วย ffmpeg 7.0.2 (`/tmp/fullff`).
- **Release = tag push;** every `push:` needs `branches: [main]`; money states created→paid→delivered→approved.
- **Wake:** rails keepalive; `brain_wake.py` hourly; Actions `brain-wake.yml` disabled; `check_ready_publisher.py`.

## 2026-12-13 (current)
- **Shorts thumb = clean `short_{sid}.jpg`**, not a captioned frame; live cover reads `shortsAspectRatio`,
  not `maxres` (205 `zKX2DB71ENw`, 235 `r_369YvzPms` fixed).
- **PCSEV 4K refused block 15.7 / CAMBI 11.9:** hard card border → **feathered edge + noise**;
  final **CRF 18 fast + grain 2 + tune grain**; **PNG cards**; word-aware Thai wrap (no one-char line).
  Measured 60 s: block 3.09, CAMBI 4.08.
- **PCSEV job timeout 90 → 150** (the length gate budgets 126 min); run 49072056002 was cancelled at 90.
- **PCSEV live 2026-12-13:** 4K 12:10 unlisted `OEQdKdtfFSQ`; build verify 3840x2160,
  -14.0 LUFS, 729.633/729.621 s; manifest had 840 → fixed 729.6; pass `--receipt` to
  `add_release_to_manifest`; live description 14 → 12.
- **PCSEV duration/cards:** `-shortest` does not trim a `-stream_loop` base → explicit **`-t`** audio;
  cards native **2688x1512** procedurally (2 s each), not 4K AI (100 min).

## 🗺️ Topic map
- `topics/*.md` · `docs/DECISION-*`/`PANEL-*`/`HEALTH.md`.
- **Rails = 10;** publishing `content/<ch>_{publish,shorts}.json`; `DAILY_CAP=3`; 1 channel = 1 account;
  delegation genx+dharma → `ch3@example.invalid`; comment writes need `force-ssl`.
- **2026-12-05:** fail-closed gate + no input = silent channel death; a HELD run must be **red**;
  device flow works from K's phone; public Actions HTML gives run status without a token.
