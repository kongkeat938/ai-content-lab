# Shorts → long-form loop (K, 2026-12-28) — what is true about it

K: *"ทำคลิป short ทุกวันและโพสต์รายวัน สะสม short … เอามาตัดต่อเป็นคลิปยาวแล้วโพสต์ แล้วก็วนลูป
ไปเรื่อย ๆ สำคัญห้ามภาพซ้ำ"*

Design: `docs/SHORTS-LOOP-2026-12-28.md`. Code: `scripts/compile_shorts_to_long.py`
(+ `scripts/test_compile_shorts_to_long.py`), `.github/workflows/shorts-compile.yml`.

## The media bridge (measured 2026-12-28, twice refused)

* A rendered Short does not survive its runner, and **YouTube refuses an anonymous download
  from both the pod and a GitHub runner** — `yt-dlp` answers `Sign in to confirm you're not a
  bot` on every player client (`tv`, `android_vr`, `web_safari`, `web`).
* Therefore the mp4 is kept as a **workflow artifact** by `publish-shorts.yml`
  (`shorts-<channel>-<run_number>`, 30 days) and `shorts-compile.yml` reads it back with
  `gh run download --pattern`. Nothing downloads from YouTube.
* Consequence to remember: the compile rail can only see Shorts whose publish run happened
  **after 2026-12-28** (the artifacts did not exist before that commit).

## The guard (5 checks, all able to fail)

Refuses: fewer than `--min-shorts` distinct Shorts · the same `video_id` twice · byte-identical
segments · two mid-frames within dHash 6 (`upload_gate.phash_bytes`) · a Short an earlier
compilation already spent (`content/<ch>_compilations.json`). All reasons print together.

A compilation is a **re-edit**: 2.5 s blurred intro card with the Thai title burned through
libass, 0.7 s crossfade, 9:16 centred on 16:9, one bed 16 dB under the voice, one −14 LUFS master.

## Traps re-hit while building it

* `scripts/progress.py` shadows the `progress` wheel, so `import static_ffmpeg` dies whenever
  `scripts/` is first on `sys.path`. Every new script that needs ffmpeg must drop the scripts
  dir from `sys.path` first (`af_short_build._static_ffmpeg()` is the pattern).
* Flat colour test clips all hash the same: a dHash reads *shape*, so a duplicate-picture test
  must differ in composition (the guard test draws a bar at a different x).
* The pod is recycled every ~15–25 min; a 3-minute 1080p render died twice with the mp4 missing
  its `moov` atom. Memory was never the cause (16 GB, 11.8 GB free). Heavy render → Actions,
  and commit/push before starting one.
