# Duplicate guard for narration text (2026-12-28)

## Why
dharma's distribution collapsed 12-05 → 12-14 (6,137 → 329 views/day) while the channel was
publishing near-duplicate TTS compilations; YouTube showed ~1,000 impressions per upload and
stopped. `upload_gate.py` refuses a duplicate *file* (md5, bed id, n-gram ≥45%) — but only after a
four-hour render. `scripts/script_dup_guard.py` judges the **text**, before the voice is made.

## How it measures
Character 6-gram Jaccard (Thai has no word spaces: a reused clause shows up as shared character
runs). `verdict` ∈ {pass, refuse, blind}; exit 1 refuses, exit 2 is BLIND.

## Where 0.35 comes from (swept, not picked)
Measured over the repository's own 2,009 narration scripts, 60 random samples, each scored against
the whole corpus:

| statistic | worst-case similarity |
|---|---|
| min | 0.053 |
| median | 0.182 |
| p90 | 0.222 |
| max | 0.254 |
| verbatim copy | 1.000 |

`DEFAULT_LIMIT = 0.35` sits 0.10 above the highest legitimate pair and far below a copy. If the
corpus ever drifts closer, this table is the thing to re-measure — not the constant to nudge.

## Behaviour
- `build_night.py` runs it before the audio step; `refuse` stops the build (exit 2),
  `blind` lets it through with a NOTE on stderr (a corpus of a few scripts cannot judge a
  duplicate), and `--allow-similar` overrides deliberately.
- The night set `content/night_auto_202653_r234` scores 0.043 against the corpus (pass).

## Guard
`scripts/test_script_dup_guard.py` — a new script passes, a verbatim copy is refused, an 80% copy
is refused, a two-script corpus is BLIND (not a pass), and both CLI exits are exercised.
