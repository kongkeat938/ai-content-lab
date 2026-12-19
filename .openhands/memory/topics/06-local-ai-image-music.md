# 06 — Local AI image + music generation (measured 2026-11-20)

Companion to `scripts/ai_scene.py`, `scripts/ai_music.py`, `docs/VIDEO-SYSTEM-NEW.md`.
Every number here was measured in this pod (4 cores, 15 GB RAM, no GPU). Pods recycle and
`/tmp` is wiped — that is why this file exists.

## Routes that do NOT work (re-measured, so nobody tries again)

| Route | Result |
|---|---|
| Gemini image (`gemini-3.1-flash-image`, `-2.5-flash-image`) | HTTP **429, free quota 0** |
| Gemini Lyria (`lyria-3-clip-preview`, `lyria-3.5`) | **429, quota 0** |
| HF ZeroGPU space `black-forest-labs/FLUX.1-schnell` via `gradio_client` | **works**: 1360×768 in 5.7 s, 1920×1088 in 13.1 s — but the free allowance is per-IP and dies after ~4 calls (`AppError ... ZeroGPU runs limit`) |
| HF Spaces upscalers (`not-lain/RealESRGAN`, `Wuvin/SUPIR`, `yuvid108c/4k-video-upscaler`, …) | **401** — not running / gated. A `/api/spaces?search=upscale` sweep returned **0 RUNNING** |
| Pollinations audio | returns text, not audio |
| `pip install realesrgan` | **fails** — `basicsr` will not build (needs old torchvision) |

## What works, and its cost

- **SD-Turbo** (`stabilityai/sd-turbo`, diffusers, `num_inference_steps=4`,
  `guidance_scale=0.0`): 512 px ≈ 39 s, **640 px ≈ 62 s**, 768 px ≈ 91.5 s, 1024 px ≈ 182.6 s.
- **RealESRGAN x4** through **`spandrel`** (not `basicsr`): weights
  `RealESRGAN_x4plus.pth` 67 MB from the xinntao GitHub release; **640 → 2560 px in 136 s**.
- **MusicGen** small: **20.42 s of audio in 144 s**; `-22.6 LUFS, LRA 1.8`.

## Trap: torch / torchvision must be a matched pair

`transformers` pulls a torchvision built against a different torch, and the symptom is
`RuntimeError: operator torchvision::nms does not exist` — which surfaces as a misleading
`Failed to import diffusers.pipelines.auto_pipeline`. Working pair measured:
`torch==2.9.0+cpu` + `torchvision==0.24.0+cpu` from `download.pytorch.org/whl/cpu`.
`transformers==4.44.2` fails to build (`tokenizers`); 5.23.0 works.

## Trap: an absolute "detail" threshold is worthless

The first detail gate used `edge_energy >= 8.0`. Measured:
synthetic hard-edged card after a **real** RealESRGAN pass = **5.98** (falsely rejected);
soft photography after a real pass = **2.44** (so no constant above 2.44 can also accept 5.98
in a useful way). Fix: compare against a **bicubic blow-up of the same frame** — a ratio.
Measured ratios: repo photography **1.36–1.88×**, SD-Turbo frames **2.53×**, resize-only model
**1.11×**. Gate at **1.15×**.

## Trap: `-stream_loop -1` + `-shortest` does not make a longer file

`test_night.py` built its "video longer than audio" case that way and the output was exactly
the audio length, so the guard could never fail. Build the defect with an explicit
`-t <audio + 4>` instead. (The verifier itself was correct all along — it reports
`video/audio length differ by 4.00s`.)

## Environment gaps on a fresh pod (not code defects)

- `ffprobe` missing → **12** tests fail. `apt-get` is not permitted (no root). Fix: download
  `ffmpeg-master-latest-linux64-gpl.tar.xz` from the BtbN builds release and copy
  `ffmpeg`+`ffprobe` into `/tmp/bin`.
- `edge-tts` missing → narration fails. `googleapiclient` missing → `test_shorts_cta_comment`
  fails.
- Full suite with those present: **111/111 pass**.

## The demo that proves the chain

`/tmp/demo1/build_multi.sh`: 5 AI scenes → 720p timeline, crossfades, Thai narration,
AI music, two-pass `loudnorm`. Measured: 19.000 s, 1280×720 yuv420p(tv, bt709), 25 fps,
−14.9 LUFS, true peak −1.5 dBFS, LRA 5.8, last-quarter frame-diff 0.98 (motion to the end).

## Text-to-video: the one free route that moves (measured 2026-12-19)

Still-image routes above all end in a photo, and moving the camera over it still
reads as a still. A **video** model was measured instead:

| Route | Result |
|---|---|
| HF Space `Lightricks/ltx-video-distilled`, `/text_to_video` via `gradio_client` | **works, no account**: 512x896 2 s = 9.8 s wall; 720x1280 3 s = 16.0 s wall (2.97 s, 89 frames, h264 30 fps). Sliders: side 256–1280, duration 0.3–8.5 s |
| same Space, after ~3 calls | **`You have exceeded your ZeroGPU quota (120s requested vs -60s left)`** — the allowance is per IP; a 3 s shot reserves 120 s of GPU, an 8 s shot 150 s. `Try again in 0:00:00` is not a real countdown (2026-10-28 saw ~20 h) |
| `HF_TOKEN` | would raise the allowance; **none is set** on this pod, and a free HF account is the only way to get one |

Consequences baked into `scripts/gen_video_ai.py`:

* ask for the **longest** shot you need (8.5 s costs 150 s of quota vs 120 s for 3 s),
  because the per-call reservation dominates;
* the Space caps a side at 1280, so a shot is **720x1280** — a motion insert for the
  4K timeline, never a 4K master (`upload_gate` refuses it as one, correctly);
* a quota answer is a **refusal** (exit 4, no file), not a retry loop; `--from-shots DIR`
  joins the shots a run already saved;
* a shot whose frames do not move is refused — measured frame-diff mean: candle 5.55,
  slow aerial drift 0.62, a `-loop 1` still 0.00 → floor 0.15.

Screen time from scarce shots: `--slow F` retimes with `minterpolate` (mci/aobmc/bidir)
and `--size WxH` re-frames, so three shots became 14.3 s. Cost measured: 0.6x slow on a
3 s 720x1280 clip = 35 s of 4-core CPU per shot; the whole 3-shot 1080x1920 build = 81 s.

Demo `docs/portfolio/media/genvideo_dharma_motion_14s.mp4`: three real Space shots
(mountain fog, temple incense, candle flame) at 2x slow motion — 1080x1920, 14.30 s,
30 fps, −14.0 LUFS, TP −2.9 dBFS (house gate is −3.0 + 0.5 tolerance = −2.5), motion mean
3.19 / last-quarter 3.46, opens and closes on black (YAVG 17.9 / 21.7). The bed is muxed
through `make_short.mux_guarded`: a WAV-only −3.3 ceiling still muxed to −2.9 dBFS, which is
why the overshoot loop exists. The bed itself gets `afade` in/out (tail measured −27.3 dB).

**Trap: `measure_shots` cannot count this kind of piece.** The same three scenes measure
**3 shots** without fades (baseline 16.49) and **1 shot** with them (baseline 20.45), and the
incense shot's own within-window motion (26-38) is as large as the change between scenes
(54-56), so no baseline (mean or median) separates them. Consequences measured 2026-12-19:
`clip_standard` would refuse an AI-motion piece as "one still is a slide-show" (`MIN_SCENES=2`),
so **do not put one on an upload rail** until the metric is replaced (needs a real visual
embedding, e.g. CLIP, not a frame-diff ratio). A fade also inflates the ratio by itself --
exclude near-black windows first if this metric is ever repaired.

Guard `scripts/test_gen_video_ai.py` (27 checks; fails when `MOTION_FLOOR` is removed;
also checks the muxed true peak, `--slow` length and `--size`).

Trap: `import static_ffmpeg` dies inside `scripts/` because `scripts/progress.py`
shadows the `progress` package (`ModuleNotFoundError: No module named 'progress.bar'`).
Copy the binaries to `/tmp/bin` and put that on `PATH` instead.

