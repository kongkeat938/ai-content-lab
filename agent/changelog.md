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
