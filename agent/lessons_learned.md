# lessons_learned.md — append-only. อ่านก่อน Preflight ทุกครั้ง.

1. **Metric ที่ผิดชื่อ ทำให้ตัดสินใจผิดทั้งปี.** `audienceWatchRatio` ของ YouTube Analytics คือ
   อัตราส่วนต่อ *ค่าเฉลี่ยของคลิปนั้นเอง* ไม่ใช่ "% คนที่ยังดูอยู่" (วัด 2026-12-29: คลิปหนึ่งคืน 1.07
   ที่ 30 วินาที ซึ่งเป็น share ของคนดูไม่ได้). ตัวเลขที่คุม watch-hours คือ **AVD (นาที absolute)**.
   → `retention_check.py` พิมพ์ AVD แล้ว และเทสต์ห้ามข้อความ "of viewers leave" กลับมา.
2. **`SystemExit("3: msg")` = exit code 1.** รหัสที่ต้องการต้องเป็นเลข: `raise SystemExit(3)`.
   (2026-12-29: ใบปฏิเสธถูกบันทึกและ push แล้ว แต่รางยังแดงเพราะเทียบ rc=3 ไม่เคยจริง.)
3. **คิวที่ลึกกว่าความต้องการ = อย่าเพิ่ม supply.** ถ้า `queue_depth >= 7` แล้ว build เพิ่มคือการเผา
   render 45 นาทีฟรี ๆ. วัดก่อนสร้างเสมอ (`longform_due.queue_depth`).
4. **ขอบเขต = 2 ช่อง (dharma, genx).** ch4/PCSEV เป็นของ AF — แม้เห็นรางแดงก็ห้ามแตะ (K 2026-12-29).
5. **เขียนไฟล์คิว (spec) ต้อง `git fetch` ก่อนเสมอ** — wake automation เขียน spec พร้อมกันได้
   (2026-12-29: rebase conflict `AA` ที่ `ramakien_22/spec.json`).
6. **ยืนยันผลด้วยของจริง ไม่ใช่ log ที่เราพิมพ์เอง**: run log บอก "committed" ยังไม่พอ ต้อง
   `git cat-file -p origin/main:<file>` ว่าไฟล์ไปถึง main จริง.
7. **Never commit a guessed cause as a fact.** If the process, actor or reason behind a
   number is not in evidence, tag it `[UNVERIFIED]` with what IS known (time, file, rail)
   -- `[UNVERIFIED: process unknown at 07:40:57Z]`. Measured 2026-12-29: a memory file
   said "today's row came from a manual counter_ledger.py run" while `git log
   docs/counters.jsonl` showed no such run. A guess in a committed file is a lie with a
   timestamp.
8. **รางที่วัด KPI ต้องมีทั้งคนซ่อมและคนดู.** 2026-12-29: `counter-ledger` (ตัววัด 4,000 ชม.)
   cron 04:43Z ไม่ยิง และมันไม่อยู่ใน `longform_due.RAILS` (ไม่มีใคร dispatch ซ่อม) และไม่อยู่ใน
   `af_daily_audit.AF_RAILS` (ไม่มีใครรายงาน) → ตัวเลข North Star เงียบได้ทั้งวันโดยไม่มีอะไรแดง.
   ตรวจด้วย sweep: ทุก workflow ที่ commit `docs/counters.jsonl` ต้องมีเจ้าของ backfill.
9. **guard ที่ดีจะดักคนเขียนเอง.** ใส่ grace 180 ให้ read job (timeout 15) → guard เดิมตอบกลับทันทีว่า
   "the morning read judges it before rail-due may act" → 120. ถ้า guard ไม่เคยล้มกับเรา แปลว่ามันไม่ทำงาน.

## 10. A vault read can flake once; retry before declaring the credential dead (2026-12-29)
`python3 scripts/gh_auth.py push` failed with "no token GitHub accepts" (vault key empty) right after
two successful pushes in the same session, then succeeded unchanged on the next call
(82b3e07..b7bd8ba). Meanwhile `KONGKEAT_GH_TOKEN` answered "Invalid username or token" and
`$GITHUB_TOKEN` is read-only, so a single failure looks exactly like a dead credential.
Rule: one retry of `gh_auth.py push` before reporting a push blocker, and report the *measured*
message rather than "credentials dead".

## 11. "No token GitHub accepts" can mean the KV vault bearer expired (2026-12-29)
Measured: `gh_auth.py push` → "no token GitHub accepts" while `GITHUB_TOKEN` answered 401 Bad
credentials. Probing the vault endpoint directly returned **HTTP 401 "Invalid or expired KV token"**
for `$OPENHANDS_API_KEY` — so `gh_auth._vault()` swallows a 401 into `None` and the failure reads like
"the saved token is wrong", which sent K looking for a new GitHub token when the real fault was the
pod's vault key. Rule: when a push fails, probe
`GET https://app.all-hands.dev/api/automation/v1/kv/ak.github.token?automation_id=<AID>` with
`$OPENHANDS_API_KEY` and report the HTTP status *before* asking K for a token. Fixes: refresh the
sandbox (new key), or register `GH_PUSH_TOKEN` as a secret (`gh_auth` reads it first).

## 12. A YouTube thumbnail URL never changes; verify the pixels (2026-12-29)
`thumbnails.set` returned success and spent 50 units, yet `videos.list` still reported
`.../maxresdefault.jpg` before and after -- because `i.ytimg.com/vi/<id>/maxresdefault.jpg` is a
stable URL pattern, not a per-upload URL. Comparing URLs would have "proved" the set failed.
The valid invariant is the image content: `set_thumbnails.matches_live(video_id, local_path, token)`
downloads the live file and compares it -- returned True on the first attempt after the set.
Rule: verify a thumbnail by pixels (matches_live), never by the URL string.

## 2026-12-29 — content quality + hook gate
13. **`scripts/progress.py` shadows the `progress` package.** `import static_ffmpeg` dies with
    "No module named 'progress.bar'; 'progress' is not a package" because scripts/ is first on
    sys.path. Locate ffmpeg/ffprobe by globbing `site-packages/static_ffmpeg/bin/*/` instead
    (`af_metadata_and_hook_guard.find_binary`).
14. **A flat "ends with a Thai mark" rule refuses real titles.** "คืนนี้ใจยังหนักอยู่" and "ได้"
    were flagged as cut mid-word; only a tone mark on a bare consonant ("น่"), sara-a/mai-taikhu, or
    a trailing leading-vowel is a real cut (`metadata_guard.tail_cut`).
15. **The 1-minute tolerance in `metadata_guard` hides short files.** A 3-second file passed behind
    "1 นาที"; the gate now uses 0.5 min.
16. **A guard test must assert the rule K holds today, not the one it replaced.** `test_hook_concrete`
    was still requiring a physical action in the dharma opening after K banned it (2026-12-29);
    it now requires a story anchor and refuses the physical words.
17. **`gen_short_scripts` uses `existing`, not `scripts`,** for the pool -- `len(scripts)` raised
    NameError only when the generator actually ran (the dry-run caught it).

## 2026-12-28 — free motion video: what is actually true
- **A still image is not motion.** Measure it: `tblend=all_mode=difference,signalstats` →
  mean YAVG per frame. 0.31 = dead, ≥1.0 = real movement. Use this as the guard for "it moves".
- **Free AI video exists but is quota-bound, not skill-bound.** ZeroGPU: 105 s of GPU per 5 s clip;
  anonymous 200 s/day, free HF account 300 s/day. 3 clips/day is the real ceiling → plan a rail
  that adds 3 shots/day and stitches, instead of promising a 25 s clip on demand.
- **`huggingface.co` website can be 403 (CloudFront) while `huggingface.co/api` and `*.hf.space` are
  200.** So token creation/sign-up cannot be automated from the pod — that is a human-at-browser step.
- Disposable-mail APIs rot: check `GET /domains` before writing any signup automation into a rail.

- 2026-12-28: YouTube refuses an anonymous download from pod AND runner (bot check on every player client). The mp4 survives only as a workflow artifact -- keep it at build time.
- 2026-12-28: a gate that runs AFTER the render burns the render and fails the rail (genx: 356/362 scripts predate the hook rule). Check a script against the gate BEFORE building it.
- 2026-12-28: hours = views x AVD. dharma 90d = 128.6 h (85.7 min/day) with AVD 5 min; at AVD 30 min the 4,000-hour target needs only 22 long-form views/day. Lengthen the session, not the count.
