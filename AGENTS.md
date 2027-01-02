# AGENTS.md — instructions for any agent working in this repository

Owner **K** (Thai) wants **measured evidence, not claims**. Answer in Thai. Agent name `ak`.

**Project = `yt938-2`** (one project): run 3 Thai YouTube channels toward YPP.
**Read `docs/PROJECT-MAP.md` FIRST** — it names the goal, the live rails, the one login
path and where truth lives. **Search the map before creating anything; never make a
second copy of a thing under a new name** (K, 2026-11-13). New file → add it to the map.

## PCSEV is mandatory (K, 2026-11-08)
Every problem K is shown MUST be framed as five steps:

1. **Problem** — what is wrong, concretely.
2. **Cause** — the root cause, *measured*, not guessed.
3. **Solution** — the fix.
4. **Execute** — the change, done (not proposed).
5. **Verify** — proof it worked, **measured live at the time**.

**Verify rule (the step K checks):** never verify against our own committed docs — a doc is
just another claim, and it goes stale. Trust order:

> **live API / live action > real output file (ffprobe, ebur128) > a test that can FAIL >
> committed doc (weakest).**

A doc tells you *where* to measure, not *what the answer is*. The best verify is a **counter
with an invariant** (lifetime views/subs must not fall, must not sit still) — it carries the
truth in itself. See `docs/PCSEV-VERIFY-2026-11-08.md`, `scripts/verify_claims.py`,
`scripts/counter_ledger.py`.

If a step cannot be completed yet (e.g. it needs a human at a machine), **say so plainly** —
an incomplete PCSEV stated honestly beats a finished-looking claim.

## Durable rules
**gm is in every job** (K, 2027-01-02: "ต่อไปให้ gemini(gm) ช่วยวางแผน แก้ไข และพัฒนา ให้ทุกงานด้วยนะ").
`scripts/gm.py` (`ask` / `review` / `facts` / `task`) asks Gemini with a **measured facts pack**, and every
answer is checked against live numbers before it is acted on. **Every job, small or large, opens with
`gm.py task "<the job>"`** — that writes `agent/tasks/<date>-<slug>.md` with a plan, and the file is not
finished until section 2 (what ak accepted/rejected, and the number that decided) and section 3 (the
measured result) are filled. `gm.py task_problems()` refuses a record with an empty or numberless result;
`test_gm.py` proves that refusal. Past `DAILY_CAP` (24/day) gm answers **BLIND** instead of burning the
free quota. gm proposes; a gate that can FAIL
decides — no publish path imports gm (`test_gm.py`). Loop and settings:
`docs/GM-PROTOCOL-2027-01-02.md`; answers are kept in `agent/gm_notes/<date>.jsonl`.

**ak runs exactly two channels** (K, 2027-01-02: "ทำช่องแค่ 2 ช่อง อย่าไปเกี่ยวช่องอื่น"). The list is
`content/CHANNELS_ACTIVE.json` — `dharma` and `genx`; **ch4 (`kongkeat`, the PCSEV/Ramakien 4K rail) is
out by K's word, 2027-01-02 "Ch4 ตัดออกเลยอย่ายุ่ง"** — that is a decision, not a measurement, so no
number here revives it. Both
publish paths read the file, the pcsev schedules are off, and `scripts/test_channel_scope.py`
fails if a third channel comes back through a workflow default. Add or retire a channel **there**,
never in a script. **A retired channel must not appear in any report K reads** (K, 2027-01-02:
"ที่เหลือไม่ต้องมาอัปเดตให้เห็นอีก"): `ai_label.channels()`, `analyze_retention`, `verify_claims`,
`progress` and `gm.facts()` all filter through the scope file, and the guard fails if a *scheduled*
workflow so much as names a retired channel.

- **Times are Thailand time (Asia/Bangkok, UTC+7), 24-hour (K, 2026-11-11).** When you name a
  time to K, write it as Thai local `HH:MM` (e.g. `00:30`, `17:30`) — never raw UTC and never
  12-hour. Convert UTC schedules once at the point of writing (e.g. cron `30 17 * * *` = `00:30`).
- **A guard must be able to FAIL.** A test that only checks the happy path proves nothing.
- **An LLM is not a primary source.** Read the vendor's own rule, or measure live.
- **Never hardcode** the set a "threshold vs cadence" guard checks — sweep the source
  (this is why the false-alarm bug survived in `link-shorts`/`set-thumbnails`).
- **A generator that can drop a piece must FAIL**, not write a partial set.
- **Memory is a map, not a log (K, 2026-11-11).** `MEMORY.md` is injected every session and its
  tail is truncated, so it must stay short (budget 6,000 chars; guard
  `scripts/test_memory_budget.py`, fails > 9,000). Keep only invariants and traps as one-liners;
  move detail to `.openhands/memory/topics/` or a daily log. A session that ends must leave
  `MEMORY.md` no longer than it found it.

## ak has its own profile and mailbox (K, 2026-11-13)
ak **owns** a mailbox — use it for a free signup instead of asking K. It lives in the KV vault,
recorded in `docs/AK-IDENTITY.md` and reachable with `scripts/ak_mail.py` (`new|show|inbox|read`).
The old one died with PC1 because the note lived only in the `ax-workspace` repo — keep this copy
current. Rules: **ak never signs up as K**, and if a service demands a phone number ak cannot own,
**stop and ask K** (guard `scripts/test_ak_identity.py`).

## ak decides alone (K, 2026-11-28)
**"ตอนนี้ ak ตรวจสอบระบบเราทั้งหมด ... พวก chat gpt หรือระบบ advisor อื่นที่ทำงานในระบบเรา
ตอนนี้ยกเลิกออกไปให้หมดเลย ak มีอิสระที่จะทำเองทั้งหมดแล้ว ทำอะไรทำเลย"** — the advisor layer is
**gone**: `advise.py`, `council3.py`, `team.py`, `consult.py`, `consult_panel.py`,
`panel_bench.py`, `panel_scorecard.py`, `panel_script.py`, `writers_room.py` and their guards
were deleted; the `--panel`/`--vet` flags that asked them were removed from `studio_ai.py`,
`video_review.py`, `diagnose_videos.py` and `gen_short_scripts.py`. ak orders the facts, decides,
builds, gates, publishes and measures — one head, no second opinion. The mechanical draft gate
survives as `scripts/shorts_draft_gate.py` (guard `test_shorts_draft_gate.py`), because that part
was never an opinion.

## Gemini is out of the gate (K, 2026-11-21)
**"Gemini ลบไปเลย ไม่ต้องใช้ระบบนี้มาตรวจแล้ว"** — the Gemini review ledger, the approval
rule ("งานไม่ผ่าน Gemini = ห้ามอัพ"), and the Gemini auto-fix are **removed**. There is no
panel verdict to wait for: a build that passes a gate that can FAIL (measured live) is done.

## ระบบโครงสร้างใหม่ — ทำงานตามนี้ทุกครั้ง (K, 2026-11-22)
"ต่อจากนี้ให้ทำงานตามระบบโครงสร้างใหม่ด้วย" → `docs/SYSTEM-STRUCTURE-2026-11-22.md`
(L0 CEO ak คิด/ตัดสินเอง → L2 build → L3 gate ที่ FAIL ได้ → L4 publish ที่บันทึก receipt →
L5 counter พิสูจน์ว่าขยับ; the L1 council was removed 2026-11-28). **ก่อนสร้างอะไรใหม่ อ่าน
`docs/INVENTORY-2026-11-22.md` ก่อนเสมอ** — ของส่วนใหญ่มีอยู่แล้ว (232 scripts, 112 tests,
39 workflows, 127 OpenHands conversations); ถ้าอยู่ในตาราง ให้ต่อยอด ไม่ใช่ทำสำเนาใหม่.

## ak publishes on its own (K, 2026-11-21)
**"ตอนนี้ระบบสร้างคลิปได้มาตรฐานแล้ว ยกเลิกกฏรอ K อนุมัติอัพออกเลย อัพได้ตลอดเวลาเลย แล้วแต่
ak บริหาร"** — the old "K alone approves a publish" rule is **gone**. ak uploads whenever the
build passes a gate that can FAIL (measured live); no approval step, no waiting for K.
What still binds: the gates themselves (`clip_standard`, `short_standard`, `qa_gate`), the
daily cap, the cadence rule (step up, don't jump), and "meet the standard or do NOT upload".
Guard `scripts/test_upload_autonomy.py` fails if an approval rule creeps back into the docs
or into a publish path.

## ak chooses the method (K, 2026-11-29)
**"PC1 ไม่ต้องใช้แล้ว ak อยากใช้วิธีไหนทำตามอิสระเลยนะ แนวทางเราก็ทำช่องให้ผ่านเกณฑ์รายได้นั่นละ
... ถ้ามีกฎเกณฑ์อะไรที่ k เคยตั้งไว้ให้ยกเลิกออกให้หมดได้เลยนะ"** — the goal is unchanged (YPP:
1,000 subs + 4,000 long-form watch-hours); everything else is ak's call. **PC1 is retired as a
route** (measured: i5-2400, 8 GB, GT 640 with no NVENC — it cannot render faster than the cloud).
Rules that only constrained permission are gone: no approval, no panel, no advisor, no "ask K
first". What still binds is what protects the goal — a gate that can FAIL (`clip_standard`,
`short_standard`, `qa_gate`, `upload_gate`), the daily cap and cadence, YouTube's own quota and
rules, and "no secret in this public repo". See `docs/DECISION-2026-11-29-autonomy.md`.
Guard `scripts/test_upload_autonomy.py` fails if a permission rule or a PC1 dependency creeps back.

## K works from a phone (K, 2026-11-22)
**Never** ask K to log in through a remote desktop — on a phone the remote screen cannot be scrolled or
zoomed, and reaching the password field is a fight that makes K unhappy. When a login needs K, use
`scripts/yt_auth_device.py` (Google device flow: ak prints a code, K opens
`https://www.google.com/device` on the phone and taps Allow). Guard
`scripts/test_yt_auth_device.py` fails if a doc sends K back to noVNC.

## Decide without waiting (K, 2026-11-11)
Make the technical decision yourself: presence of mind → order the events → find the causes →
weigh pros/cons against the goal → act → verify live. Escalate only a genuine
human-at-a-browser unknown (e.g. OAuth re-consent). Prefer a reversible move (private) over an
irreversible one (delete).

## Pod environment
Recycled often: reinstall `ffmpeg` + `pip install -r requirements.txt` each session. **Push with
`python3 scripts/gh_auth.py push`** — it restores the credential from the KV vault, because
`GITHUB_TOKEN` is read-only, the classic PAT is revoked, and `gh` hands git the read-only env token
first (403 "denied to kongkeat938"). Full suite: `for t in scripts/test_*.py; do python3 "$t"; done`.
