# SHORTS LOOP — Short รายวัน → สะสม → ตัดต่อเป็นคลิปยาว → วนซ้ำ (K, 2026-12-28)

K's order: *"ทำคลิป short ทุกวันและโพสต์รายวัน สะสม short ได้เอามาทำคลิปยาวรวบรวมแล้วเอามา
ตัดต่อเป็นคลิปยาวแล้วโพสต์ แล้วก็วนลูปไปเรื่อย ๆ สำคัญห้ามภาพซ้ำ"*

## The loop, and the file that owns each step

| step | who does it | state it leaves |
|---|---|---|
| 1. build today's Shorts | `make_short.py` / `af_short_build.py` (existing) | `work/ch1_shorts/<n>/*.mp4`, spec json |
| 2. gate + publish | `short_standard.py` → `publish_shorts.py` (existing, cap 3/key/day) | `content/ch1_shorts.json` entry with `video_id` |
| 3. accumulate | the ledger itself — nothing new | `art_ledger_<ch>.json` = every picture ever used (md5 + dHash) |
| 4. cut a compilation | **`compile_shorts_to_long.py` (new, this doc)** | `content/<ch>_compilations.json` + the long mp4 |
| 5. publish the long-form | `publish_longform.py` / `upload_gate.py` (existing) | watch-hours counter |
| 6. repeat | step 1; step 4 refuses Shorts already spent | loop closes itself |

## "ห้ามภาพซ้ำ" is enforced in three places, each able to FAIL

1. **Inside a Short** — `make_short.unique_art()` claims md5 + dHash into `art_ledger_<ch>.json`
   before an image may be used (525 md5 / 282 dHash for genx on 2026-12-28).
2. **Between Shorts and a compilation** — `compile_shorts_to_long.check()` refuses when two
   segments are byte-identical, or when their mid-frame dHash distance <= `--max-phash-distance`
   (default 6), or when the same `video_id` appears twice.
3. **Across compilations** — the ledger `content/<ch>_compilations.json` records which Shorts were
   spent; a spent Short is not a candidate again (the compiler filters it out and refuses if the
   remaining library is under `--min-shorts`).

A refusal prints every reason at once, not the first: `REFUSE: <reason>` on stderr, exit 1.

## A compilation is a re-edit, not a concatenation

The 2026-12-05 lesson was that repetitive volume earns 0 views, so the compiler never ships a
raw join: 2.5 s blurred intro card with the Thai title burned through **libass** (`drawtext` does
not shape Thai vowels — repo trap), 0.7 s crossfade between segments, 9:16 Shorts centred on a
16:9 frame, one music bed `assets/music` 16 dB under the voice, one `loudnorm I=-14` master.

## Usage

```bash
# what would it do?
python3 scripts/compile_shorts_to_long.py --channel genx --shorts-dir work/ch1_shorts \
    --out work/long/genx_compile.mp4 --dry-run

# build it (refuses below 5 distinct Shorts unless --allow-few is passed for a rehearsal)
python3 scripts/compile_shorts_to_long.py --channel genx --shorts-dir work/ch1_shorts \
    --out work/long/genx_compile.mp4 --title "รวม 7 เรื่องที่ทำให้ใจเบาลง" \
    --bed assets/music/bed-lyria-calm.mp3
```

Guard: `scripts/test_compile_shorts_to_long.py` (5 checks: too few / byte-identical / clean build /
length / spent Short refused). It runs the real ffmpeg build, not a stub.

## Cadence (unchanged rules still bind)

- Shorts: daily, `DAILY_CAP=3` per channel-key, `short_standard` gate before upload.
- Compilation: only when `--min-shorts` distinct, unspent Shorts exist — no fixed day, because a
  thin library is exactly what makes a compilation look repetitive.
- Long-form cadence still steps up rather than jumping (`longform_cadence.py`).
