# YPP — what the channels actually earn (measured 2026-12-22)

Read from the YouTube Analytics API on this date, window **2026-11-22 → 2026-12-22** (30 days),
split by the duration of each video (`videos.list` contentDetails): a file over 180 s is long-form,
which is the only kind of watch time the 4,000-hour threshold counts.

| channel | subs | videos | 30d views | 30d hours | long-form h / views | Shorts h / views | subs +30d | hours needed / month |
|---|---|---|---|---|---|---|---|---|
| Farmmer — ธรรมะก่อนนอน | 226 | 256 | 32,107 | 127.0 | 47.2 h / 928 | 64.4 h / 25,226 | 74 | 333 |
| ตาต้า GenX — ปรัชญาชีวิต | 235 | 243 | 19,441 | 69.9 | 21.2 h / 574 | 40.1 h / 15,374 | 40 | 333 |
| ห้องเพลงของเรา | 30 | 111 | 7,582 | 175.5 | 165.4 h / 4,831 | 4.3 h / 1,519 | 16 | 333 |
| PCSEV | 15 | 125 | 778 | 5.1 | 4.0 h / 104 | 0.9 h / 672 | 3 | 333 |

## What the numbers say

1. **Long-form is the only currency, and it is the scarcest.** dharma earns 47 long-form hours a month; the threshold needs 333. Shorts earn more hours than long-form on dharma and genx, and none of it counts.
2. **music converts best** — 165 long-form hours from 4,831 views, because a song is watched to the end; but it has the fewest subscribers, so it is the farthest from the 1,000-sub half of the threshold.
3. **Subscribers are the second wall.** dharma and genx sit near a quarter of 1,000 after two months of daily uploads; music gained 16 in a month.
4. **Volume is not the lever.** Measured the same day: four dharma long-forms went live in one morning and every one sat at 0-2 views, while the same channel's Shorts reached 79 and 938. A fifth near-identical file adds no hours.

## What changed today

- `longform_cadence.py` + `publish_batch.py --max-per-day 1`: one long-form per channel per Bangkok day (guard `test_longform_cadence.py`).
- The mural queue is refilled (`content/af_longform/ramakien_10`) and gated by `test_af_longform_specs.py`, so `build: pcsev` no longer runs red for want of a spec.

## What this implies for the next build

Hours per view is the number to move, not views. A 12-minute episode watched for 3 minutes earns 3 minutes; the same episode with a reason to stay (a single question answered slowly, chapters that promise the next one) earns more. The next experiment should be measured against this table: same channel, same cadence, one variable changed.

_Method: `youtubeAnalytics.reports` (metrics views, estimatedMinutesWatched, subscribersGained; dimension video, top 40 by minutes) joined with `videos.list` durations. A video outside the top 40 by minutes cannot change the conclusion._
