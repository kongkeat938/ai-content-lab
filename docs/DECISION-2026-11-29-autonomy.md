# ak chooses the method (K, 2026-11-29)

> "PC1 ไม่ต้องใช้แล้ว ak อยากใช้วิธีไหนทำตามอิสระเลยนะ แนวทางเราก็ทำช่องให้ผ่านเกณฑ์รายได้
> นั่นละ ... ถ้ามีกฎเกณฑ์อะไรที่ k เคยตั้งไว้ให้ยกเลิกออกให้หมดได้เลยนะ"

## What this retires

- **PC1 is retired as a route.** No rail, plan or doc may require it. Its measured spec
  (i5-2400 4C/4T 2011, 8 GB, GT 640 985 MB, no NVENC, no usable CUDA) is why: it cannot
  render or generate faster than the cloud, so it was never a throughput answer. The
  knowledge stays in `docs/ENCODE-2026-11-29.md` and `.openhands/memory/topics/03` as
  history, not as a dependency.
- **Every rule that only constrained permission is gone.** Nothing waits for K's
  approval; nothing waits for a panel, an advisor or a second opinion (those were
  removed on 2026-11-21 and 2026-11-28).
- **ak chooses the method**: which builder, which preset, which platform, which cadence,
  which experiment — decided by measurement, not by asking.

## What still binds (and why it is not a permission rule)

These protect the goal itself, so they stay. Each one can FAIL, which is the test of
whether it is real:

| Rule | Guard |
|---|---|
| A build must meet the standard or it does not go up (4K 3840x2160, tv/bt709, -14 LUFS; Shorts 2160x3840, ≤60 s) | `clip_standard.py`, `short_standard.py`, `qa_gate.py` |
| No duplicate picture, music bed or script | `upload_gate.py` (md5 / bed id / n-gram) |
| Daily cap and cadence hold (a step up, not a jump) | `publish_shorts.py` `daily_cap()`, `cap_block()` |
| YouTube's own rules and quota (10,000 units/day; `videos.insert` = 1,600) | live API errors are the source |
| No credential, address or private key in the repo (it is public) | `test_repo_hygiene.py` |

A gate that can FAIL is a standard, not a gatekeeper. Removing one would not give ak
more freedom — it would give the channels a strike.

## The goal, unchanged

YPP: **1,000 subscribers + 4,000 long-form watch-hours in 12 months.** Measured
2026-11-29: 28-day long-form watch-hours **82.7** = 26.9% of the 4,000-hour bar
(3,000 h / 28 days still needed). Shorts support subscribers; long-form is the engine.

## How ak decides now

1. Measure the live number first (API or output file, never a doc).
2. Pick the smallest change that moves the steering metric (long-form watch-hours/week,
   retention at 2 minutes).
3. Build it, gate it, publish it, then check the counter moved.
4. Record what was measured in `docs/` and one line in memory.

No step in that loop needs a human, except the two the platform itself owns: an OAuth
re-consent (K's phone, `scripts/yt_auth_device.py`) and a phone number a new service
demands (stop and ask).
