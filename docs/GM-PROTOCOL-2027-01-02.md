# gm in every job — the loop (K, 2027-01-02)

K: "ต่อไปให้ gemini(gm) ช่วยวางแผน แก้ไข และพัฒนา ให้ทุกงานด้วยนะ". gm is therefore a standing part of
every job. What it is not is a judge: a verdict has to come from a measurement that can fail.

## The loop, every time
1. **gm proposes** — `python3 scripts/gm.py ask "<question>"` or `gm.py review <file>`.
   The question travels with a *facts pack* built from the repository (`gm.py facts`): the watch-hours
   sample, the active channels, the long-form split, and the money plan in force.
2. **ak measures** — the proposal is checked against live numbers (Analytics API, ffprobe, a test).
   Anything gm asserts must be reproducible here or it is discarded.
3. **A gate decides** — `clip_standard` / `short_standard` / `qa_gate` / `upload_gate` /
   `verify_night` / `script_dup_guard`. No publish path imports gm; `test_gm.py` fails if one does.
4. **Record** — the answer is kept in `agent/gm_notes/<date>.jsonl`; what was accepted or rejected,
   and the number that decided it, goes into `agent/changelog.md`.

## Settings that are load-bearing (measured 2027-01-02)
| setting | why |
|---|---|
| `MODEL = gemini-3.5-flash` | `gemini-2.5-flash` answers **404** for new keys; `gemini-3.1-pro` has a **0-token free quota** (429 on the first call) |
| `thinkingConfig.thinkingBudget: 0` | without it the model spends the output budget thinking and returns ~300 characters |
| facts pack never empty | an empty pack makes gm invent facts — `ask()` exits **2 BLIND** instead |
| free tier | daily quota: one considered question beats ten vague ones |

## The failure this protocol already caught
Asked to choose two channels, gm computed long-form hours ÷ **total** views and concluded ch4 was
7.4x more efficient than dharma. Total views include Shorts, so the ratio was an artifact. The real
long-form-only split (`docs/longform_split_2027-01-02.json`) is 1,006 views / 18.6 h (ch4),
595 / 12.6 h (genx), 400 / 6.9 h (dharma) — per-view 1.11 / 1.27 / 1.03 minutes. gm's *conclusion*
(ch4 belongs in the pair) survived; its *arithmetic* did not, and the facts pack now carries the
long-form split with an explicit "never divide by total views" line.
