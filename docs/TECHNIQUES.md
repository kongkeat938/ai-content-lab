# Techniques and free tools (learned 2026-12-09)

Written from a survey of free/open-source video practice, and kept only where it
fits our rails: ffmpeg on a runner, no paid API, nothing repeated.

The measurement that orders everything here: 60–75% of long-form viewers leave
inside the first 60 seconds, and whoever passes minute five watches to the end
(`docs/RETENTION.md`). So the tools below are listed by what they can do in the
first two minutes.

## 1. What to add to the first two minutes

| Technique | Tool (free) | How we use it | Why |
|---|---|---|---|
| Ken Burns / slow push on each still | `ffmpeg zoompan` | already in the card builder — keep the zoom *visible* in the first 10 s (0.0015/s at 4K, not 0.0005) | a still frame with no motion reads as a frozen video and people leave |
| Word-timed captions burned in | `faster-whisper` + `ffmpeg subtitles` | transcribe the narration, burn 3–5 word chunks at the bottom | holds viewers who watch with sound off; also makes the promise readable at 0 s |
| Cuts on the beat | `ffmpeg` xfade (≤6 per pass) | cut card changes to the music bed's bar length | rhythm change is what stops the scroll |
| Sound bed that starts immediately | `sidechaincompress` + `loudnorm` | music under voice, ducked 14–16 dB, present from frame 0 (we already measure -14 LUFS) | silence or a bare voice in the first seconds sounds unfinished |
| One clear line on screen | `drawtext` | the "what you get tonight" sentence as the first title card | matches the thumbnail promise (`opening_hook.py` enforces the words) |

## 2. Tools worth adopting (all free, all run offline)

- **faster-whisper** — CPU-capable transcription, produces SRT with word timings. Turns captions into a one-command step, no API key.
- **Auto-Editor** — removes silence automatically. Useful for the spoken intros we record ourselves, not for TTS.
- **Subtitle Edit / Aegisub** — fix timings and style ASS subtitles when a caption pass looks wrong.
- **RIFE / `minterpolate`** — frame interpolation. Only for the card zoom, never to fake a frame rate.
- **Real-ESRGAN** — already used; keep it as the only upscaler, and only on 960-px cards so the result is native 4K.
- **ComfyUI / SDXL (local)** — free alternative to the paid image API when the Gemini key is out; same prompt style, slower.
- **Blender (headless)** — only if we ever need real camera moves; ffmpeg covers what we do now.
- **DaVinci Resolve free** — reference for colour, not for the rail (it is not scriptable in our runner).

## 3. Free asset sources and what their licences actually allow

| Source | Commercial | Credit | Content ID risk | Use for |
|---|---|---|---|---|
| Pexels (API, free key) | yes | no | can be claimed if another uploader used the clip — keep the source URL as proof | b-roll, 4K backgrounds |
| Pixabay | yes (Content Licence) | no | some tracks registered with Content ID | music beds, ambience |
| Coverr | yes | no | low | cinematic b-roll (ch4 already uses it) |
| Mixkit | free licence only — the "Restricted" clips are non-commercial | no | low | check the label per clip |
| Freesound | per sound: CC0 / CC BY ok, NC not | CC BY needs credit | not stated | single sound effects |
| YouTube Audio Library | yes | no | copyright-safe by YouTube's own statement | safe default for beds |

Rule we keep: **our own generated art is the default**; stock is a fallback, and
every stock file is recorded with its source URL in the ledger so a Content ID
claim can be answered.

## 4. Next three experiments (in order)

1. **Captions on the first two minutes only.** Transcribe with faster-whisper, burn 4-word chunks. Measure `keep_2min` on the next build against the 25% baseline in `docs/RETENTION.md`.
2. **Visible motion at 0 s.** Raise the zoompan rate on the opening card and drop the fade-in to 1 s. Measure the first bucket of the retention curve (0–55 s), where we currently lose 60%.
3. **Open with the strongest line.** Reorder the spec so the single best sentence of the whole script is line one, then re-run `opening_hook.py` and compare `keep_60s`.

Each experiment changes one thing and is judged by the same two numbers, so the
result is attributable rather than a guess.
