# RETENTION — why the long-forms do not earn watch-hours (measured 2026-12-15, 20:20 Thai)

Goal: YPP = 1,000 subs + 4,000 public watch-hours. **Shorts views do not count.** So the only
counter that matters is long-form watch time, and it is set by `views x time watched`.

## 1. Problem
- Counters at 20:20 Thai: genx 63,584 lifetime views / 254.5 h / 240 subs gained;
  dharma 73,104 / 333.0 h / 235. Daily growth in watch time is **0.3-3.2 h**.
  587 h of 4,000 at ~2.3 h/day is ~1,500 days.
- A long-form (87-98 min) gets **34-190 views** and **46-341 watch-minutes**.

## 2. Cause (measured, not guessed)
**Retention curve** (`audienceWatchRatio`, YouTube Analytics, 9 long-forms, both channels):

| video | min | views | kept @2% | @10% | @25% |
|---|---|---|---|---|---|
| jntlkwip0Us (dharma) | 98 | 190 | 0.25 | 0.09 | 0.06 |
| lZ3HJ9aZwJs (dharma) | 94 | 101 | 0.25 | 0.07 | 0.06 |
| 3ktmh37ofsE (dharma) | 94 | 88 | 0.23 | 0.03 | 0.03 |
| w0RI9wiyfKM (dharma) | 95 | 71 | 0.26 | 0.08 | 0.05 |
| r7Z5GERGfFk (genx) | 93 | 58 | 0.42 | 0.09 | 0.09 |
| a1JLXA2_u2k (genx) | 98 | 74 | 0.23 | 0.05 | 0.03 |
| HBc7RlTCals (genx) | 93 | 34 | 0.18 | 0.03 | 0.03 |

**73-82% of every long-form audience leaves inside the first two minutes**, then a flat 3-9% tail
stays for hours. The cliff is identical on all nine, so it is structural, not a bad script.

**Traffic source** (Dec 1-14): SHORTS 11,338 + 15,399 views for ~3,400 min (Shorts time, not YPP
hours). The watch time that does count comes from **RELATED_VIDEO**: 203 views/686 min (genx) and
317/1,261 (dharma) = **3.4-4.0 min per view**. YT_SEARCH gets 438 views for 32 min (they leave at
once). So the engine is "YouTube suggests us next to another video", and the 2-minute cliff decides
whether that suggestion becomes watch time.

Audio is not the cause: the shipped night file has sound from 2.5 s, -14 LUFS throughout, no dead
air in the first 150 s (measured with `ebur128` on the Release asset). Picture is not letterboxed
mid-video (content fills 76-96% of height at 1200 s and 3000 s).

## 3. Solution
One measurement and one experiment, in that order.
1. `scripts/retention_check.py` (guard `test_retention_check.py`, proven to fail on a mutated
   `at()`) — prints kept@2/10/25% per long-form and names the cliff. This is the number the next
   build is judged on; a view count hid it.
2. The 2026-11-18 fix (keep a micro-action running through the first piece) is already in
   `gen_night_scripts.py` and the cliff survived it, so the opening *text* is not the lever that
   remains. The open hypotheses, in order of what is cheap to test: (a) the click does not match the
   first frame (thumbnail is a text card, the video opens on the same text card), (b) a TTS voice
   with no ambience bed reads as "cheap" in the first seconds (the bed sits at -30 LUFS, 16 dB under
   the voice), (c) the audience arriving from Shorts-adjacent suggestions simply does not want
   90 minutes.

## 4. Execute
- `scripts/retention_check.py` added; run it after every long-form publish
  (`python3 scripts/retention_check.py --slug dharma --days 20`).
- No content change is made on a guess. The next night build is the control; the number to beat is
  **kept@2% >= 0.40** (best so far 0.42 on one genx video, dharma 0.23-0.26).

## 5. Verify
- Live read at 20:20 Thai, 2026-12-15 (above). Re-run `retention_check.py` after the next night
  upload (due 2026-12-16 19:30 Thai) and compare kept@2% against the table.
- Counter invariant: `docs/counters.jsonl` must not fall and must not sit still (the 2026-12-15 row
  is today's, so its +0 is partial data, not a stall).

## Open decision for K
- **A. Keep the format, add volume** (up to 3 long-forms/day; runner time is free on a public repo).
  Arithmetic at today's numbers: 2 h watch time per video x 3 = 6 h/day, still ~2 years.
- **B. Change the product to something people leave playing** (long ambience/sleep audio: 1,000
  views x 20-60 min = 330-1,000 h per video, 100x today's per-video yield). Costs a new audio
  pipeline and a render strategy (a 3-hour file exceeds the 290-minute runner wall at RATE 3.0, so
  it must be built in parts and joined with `-c copy`).
- The measurements above support B on yield and A on risk. Nothing local can settle it: it is a
  business decision.
