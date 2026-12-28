# AF_MORNING_PROMPT — the 07:00 command set (K directive 2026-12-28)

At 07:00 Bangkok, one command walks the day's tasks in order, each through the file that owns it.
Nothing here is a second implementation: the morning run *calls* the owners.

**Read this before using it.** The command *executes* three tasks (audit, dispatch, queue). The
other eight are real tasks with their own clocks or their own repo, so the run **maps** them
instead of running them: every summary prints a `not run from this repo` table with the owner and
the reason. Three green rows never mean eleven tasks were checked (that misreading happened on
2026-12-28, when a hand-run showed three green rows).

**It also starts work.** Measured 2026-12-28 17:21 Bangkok: pasting the command in an afternoon
session dispatched `watch-hours` and `pcsev-short-af` (a 45-minute render class). So the run
dispatches only between **06:30 and 10:30 Bangkok**; outside that window it reports and plans
only, and the summary says so in its header.

```bash
python3 scripts/af_morning.py --plan      # every task, its owner, and why eight are not run here
python3 scripts/af_morning.py --dry-run   # read everything, dispatch nothing, comment nowhere
python3 scripts/af_morning.py --issue     # the clock's call: run, dispatch if in window, comment once
```

The clock is `morning-run.yml` (GitHub cron, free). Interval policy is at the end.

---

## Paste-able prompt (for an agent that has this repo checked out)

> You are AF. Run the 07:00 morning sequence. Do not invent a check that already has an owner,
> and do not report green on anything you could not read — say BLOCKED.
>
> 1. `python3 scripts/af_daily_audit.py --issue` — five verdicts, one issue per day.
> 2. `python3 scripts/longform_due.py --dispatch` — only between 06:30 and 10:30 Bangkok, and only
>    for fires that came and went; outside the window run it without `--dispatch`, which only
>    reports. Never dispatch a rail that is running or queued.
> 3. `python3 scripts/pcsev_next_story.py` — rc=1 with "no mural story queued" means the queue is
>    empty: write the next spec (requirements in the table below) before doing anything else.
>    rc=1 with a traceback means the owner is broken, which is BLOCKED, not an empty queue.
> 4. Report: one line per task, verdict + the evidence it was read from, and the list of tasks this
>    run did not execute. Never let three rows read as a whole-day pass.

---

## Tasks, owners, and the requirement each one must meet

| # | task | owner (single) | the requirement — a run that misses it is not a pass |
|---|---|---|---|
| 1 | audit | `scripts/af_daily_audit.py` | 5 checks (queue, manifest, cadence, rails, analytics), each read from the rail that owns the fact. A check that cannot be read is BLOCKED and turns the verdict red. The issue is updated by title, never duplicated. |
| 2 | dispatch | `scripts/longform_due.py --dispatch` | dispatch only rails whose fire came and went with no run inside their grace, and only in the 06:30-10:30 Bangkok window; never double a rail that is running or queued; the one cancel it does is a run past its **own** `timeout-minutes` (a zombie holding the concurrency group) — **never `gh run cancel` a build to "correct" it** (measured 2026-12-22: the cancel landed after the render finished and the upload died). |
| 3 | queue (content) | `scripts/pcsev_next_story.py` + `content/af_longform/<ep>/spec.json` | ≥ **7,344 chars** of narration (8.5 min at 14.4 ch/s); first section ≤ 30 s spoken at 8.7 ch/s (≈ ≤260 chars); `engine: "explainer"`; every picture carries `title`, `url`, `license`, `artist`, `page`; no picture used twice; same temple (Wat Phra Kaew); Thai narration only, **no Latin letters**; a title that names a character needs a picture of that character. Gate: `python3 scripts/test_af_longform_specs.py`. |
| 4 | build | `.github/workflows/pcsev-af.yml` | nothing else in flight before dispatch (one build at a time); 4K 3840×2160; the audio must pass `av_audit` — **≥ 7.5 kHz** bandwidth since the 2026-12-28 lossless-join fix, peak ≤ −1 dBFS, no long silence; QA grade at or above the review gate. |
| 5 | publish | `pcsev-drain.yml` → `publish_batch` | at most **one long-form per Bangkok day**; a `held_unwatched` row is never published and is never retried by the publisher — it needs a re-render then a re-dispatch; `EXIT_WAITING` (rc=3) is a deferral, not a failure. |
| 6 | reach | `analytics.yml` + `watch-hours.yml` | a snapshot newer than 36 h, read from `content/analytics_ledger.json`; watch-hours per week is the lane's steering number, and a stale ledger means nobody is watching the number the lane is judged on. |
| 7 | covers / shelves | `covers-daily.yml`, `unlist-video.yml`, `ai-label.yml` | thumbnails land where the manifest looks for them; a video AF did not publish is not AF's to unlist. |
| 8 | scope | `channel_scope` (AF-DESIGN-CLAIMS) | AF runs `pcsev*` rails only. `genx-longform`, `night-compilation`, `publish-batch`, `publish-shorts`, `motion-rail` belong to the agent — AF must not dispatch, edit or monitor them. |
| 9 | cash lane | `tools/af_revenue_verify.py` | a payment counts only when the payer is **not AF and not K** and a block timestamp proves it. Platform credits, views, subs, self-payments and K→AF transfers are not cash. |
| 10 | trade lane | `tools/af_trade_heartbeat.py` | read the book from the chain (balance is a fact, a data file is not); a missing price is UNKNOWN, never 0; no decision in 6 h is reported as idle, not dressed up as one. |
| 11 | brain half | `tools/af_eval.py`, `tools/af_memory_hygiene.py`, `AF_MASTER_TASK_REGISTRY_v2.json` | runs where `AX_MASTER_BRAIN` is reachable (a session or the pod). From the public repo it is **BLOCKED** — say so; never green by silence. |

---

## Interval policy — free, and chosen for the way GitHub actually behaves

| job | interval | why this one |
|---|---|---|
| `morning-run` | `0 0`, `20 0`, `5 1`, `30 2` (UTC) = 07:00, 07:20, 08:05, 09:30 Bangkok | cron drops most fires in this repo, so the day gets four chances. Re-running is cheap because every step is idempotent, and being late is harmless — the publish slot is the constraint, not the clock. |
| `rail-due` | hourly `:07 :27 :47` **+ `workflow_run` on every rail that finishes** | the event-driven trigger is the only one this repo has never seen dropped (2026-12-03). This is the real safety net; cron is the fallback. |
| `pcsev-hourly` | hourly `:07` | notices a silenced channel within the hour. |
| `pcsev-drain` | every 3 h at `:45` | publishes inside the Bangkok day without a human. |
| `analytics`, `watch-hours`, `covers-daily` | daily, off-peak UTC | one API-heavy read per day is inside the free quota. |
| `tests` | daily `18:20` UTC | the suite once a day is enough to catch a broken rail before the morning. |

Nothing here is paid: public-repo Actions minutes are free, and the effectiveness comes from
layering an event-driven trigger over cron, not from buying a scheduler.

## Known residual risks — stated, not hidden

| risk | what it would look like | what covers it today |
|---|---|---|
| all four fires dropped (cron drops most fires in this repo) | a day with no audit issue and no morning comment | `daily-audit.yml` keeps its own `00:00Z` line as a fifth chance; `rail-due` fires on every `workflow_run`; the pulse/dead-man page lives in the brain half |
| brain half unreachable (private repo, no Actions on a session) | tasks 9-11 unread | printed as `not run from this repo` in every summary, and `af_eval`/`af_memory_hygiene` run in the pod or a session |
| a fire lands after 10:30 Bangkok (delayed queue) | a dispatch that the day did not need | the window check runs at execution time, not at schedule time, so a late fire degrades to report-only |
| the day's publish slot already used | a second long-form in one Bangkok day | `publish_batch` cadence gate, not this runner |
