# changelog.md — self-upgrades, hypothesis, test result, rollback decision

## 2026-12-29.1 — retention report now prints the number that sets watch-hours
- **Hypothesis:** the KPI we steered by ("kept at 2% of the file") is a *relative* ratio, so a
  20-minute clip and a 90-minute clip were being compared as if the same quantity, and the report
  said "% of viewers leave", which the metric cannot say.
- **Change:** `retention_check.py` now asks the Analytics API for `estimatedMinutesWatched,views`
  per video and prints `avg X.XXm (Y% of the file)` beside the ratio; the cliff line names the
  average view duration. Test `test_retention_check.py` grew 3 checks and one **negative** check
  ("of viewers leave" must not appear).
- **Test result:** 13/13 checks pass; live run on 4 channels (2026-12-29) — values below.
- **Measured after the change:** dharma `Tkm-7OZ9Zi8` 85 min → **AVD 0.13 min (0.1%)**;
  genx `N_EMtzKZNc4` 90 min → 0.70 min, `4teXTjRtZx4` 87 min → 1.58 min, `mPnuzHoadAY` → 0.29 min;
  (reference, not mine) music ch3 72-75 min → 1.75-4.23 min.
- **Rollback:** none needed (additive fields; old JSON keys unchanged). `v_prev` = commit before this.
- **Risk accepted:** one extra Analytics call per video per run (~free, quota 10k/day).
- **Promotion decision:** promoted, because it removes a mislabeled KPI (no performance claim).

## 2026-12-29.2 — remediation of the 2026-12-29 FAIL audit
- **v_prev** = `17e1127` (verified pre-edit HEAD, per the updated governance rule).
- **Purged a guess:** `.openhands/memory/2026-12-29.md` claimed today's counter row "came from a
  manual `counter_ledger.py` run"; `git log docs/counters.jsonl` shows the rail last ran 12-28 13:39Z,
  so the origin is now `[UNVERIFIED: process unknown at 07:40:57Z]`, and the same tag is in
  `agent/state.json`. Rule 7 in `lessons_learned.md`: never commit a guessed cause as a fact.
- **Silent bug fixed:** `views == 0` produced `avg = 0.0` → the clip was chosen as the worst and
  reported as "keeps 0.00 min", a cliff that does not exist. Now `avg_min/share = None` → the line
  reads `no data in window`, the cliff uses only measured rows, and a channel with no watch time
  prints "BLIND, not zero".
- **Windows labelled:** the line is now `lifetime_views=N  {days}d_AVD=X.XXm (Y% of the file)` so the
  lifetime count and the windowed average cannot be divided into a wrong AVD.
- **YPP note corrected:** `state.json` now separates long-form AVD (the 4,000-hour criterion) from
  channel-wide AVD including Shorts, with the formula `needed_views = 240,000 / longform_AVD`.
- **Orphan wired:** `counter-ledger.yml` runs the report daily for genx+dharma with
  `--quota-log docs/quota_log.jsonl`, and commits the log with the counter. `set -o pipefail` so a
  failing report is not hidden by the `tee`; no `|| true`.
- **Bugfix exception used:** A/B ≥5% is impossible for a mislabeled metric, so promotion rests on
  deterministic regression tests. Both new guards were **proven to fail** by mutation: removing the
  zero-view guard → 2 FAIL; removing `set -o pipefail` → 1 FAIL; restored → 22/22 PASS.

## 2026-12-29.3 — the North Star measurement had no watcher and no repair
- **rollback_sha** = `b04201d` (verified `git rev-parse HEAD` before editing).
- **Measured gap:** `counter-ledger` (cron `43 4 * * *`) — its 2026-12-29T04:43Z fire produced
  no run (last run `2026-12-28T13:39Z`), it is absent from `longform_due.RAILS`, and
  `af_daily_audit.AF_RAILS` does not watch it either. A dropped fire on the only rail that
  measures the 4,000-hour criterion goes unrepaired and unreported.
- **Change:** roster entry `counter-ledger: grace 120` (the existing guard caught my first 180:
  a read job with `timeout-minutes: 15` must repair inside 120 min or the morning read judges it
  first) + `counter_backfill_problems()` in `test_longform_due.py`, which **sweeps the workflows**
  for anything committing `docs/counters.jsonl` and fails if it has no backfill owner.
- **Tests:** `test_longform_due.py` OK; mutation (entry removed) → `FAIL: counter-ledger commits
  the counter ledger but no rail backfills its lost fire`; restored → OK.
- **Still open (recorded, not fixed):** the 07:00 audit's `AF_RAILS` does not watch the counter
  either — that file is AF's monitor, so the change belongs to them, not to this cycle.

## 2026-12-29.4 — K's audit question: are ALL manifest reads guarded?
- **rollback_sha** = `4bafebf` (verified `git rev-parse HEAD` before this cycle's edits).
- **Inventory (grep, not memory):** `manifest` appears in `longform_due.py` at 43/44 (only the two
  publish rails declare one), 195/203 (`queue_depth` does `(manifest or {}).get(...)`), 240
  (`_load_manifest("")` returns `{}`), 418 (`conf.get("manifest", "")`). **One** read site in the
  check path, already defaulted. No `daily_cap` / `last_published` manifest function exists here.
- **Proof by execution:** the whole `check("counter-ledger", True)` path with the network stubbed
  returns rc 0 and builds `{"ref": "main", "inputs": {}}` — no manifest touched.
- **Now guarded:** `test_longform_due.manifestless_dispatch_problems()` runs that path forever.
  Mutation (`conf.get` -> `conf["manifest"]`) → `FAIL: dispatching a manifest-less rail raised
  KeyError: 'manifest'` + `FAIL: ... built the wrong dispatch body`; restored → OK.
- **Live, after the fact:** rail-due run 52495715245 log (09:57:53Z) prints
  `counter-ledger: ok -- next fire 2026-12-30 04:43Z is not due yet` — the entry is evaluated in
  production and does not re-dispatch a rail it already repaired.
