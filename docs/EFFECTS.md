# Effect and storytelling library (learned 2026-12-09)

Two halves: **structure** (what happens each second) and **look** (the filters).
Both are written to be applied by the rails, not admired.

`scripts/effects.py` implements the look builders as testable strings;
`scripts/test_effects.py` checks them (and runs them through ffmpeg when it is
available).

## 1. Structure for a Short (30–60 s)

Three acts, compressed:

| Time | Act | What must happen |
|---|---|---|
| 0–3 s | hook | one line of text + one visual change; must work **with sound off** |
| 3–35 s | build | 2–3 escalating beats, one idea only |
| last 2–7 s | payoff | the emotional shift, then loop back to the hook |

- **Beat every 3–7 s.** A beat is a change: cut, caption, camera move, tone
  shift, sound. If nothing changes in 15 s, that is a dead zone.
- **Stacked micro-payoffs** every 8–10 s for anything longer than 30 s: each
  small problem-solution resets curiosity.
- **Open loop**: a hook promises, an open loop holds — resolve it only at the end.
- **One idea per Short.** Cramming two is the most common cause of early drop.
- Target: 60–80% retention through 30 s. Our current Shorts run 25–85 s average
  view with several above 100% (rewatch), so the rhythm is working; the long-form
  is where the structure is missing.

## 2. Structure for a long-form (30–45 min)

- **0–2 min**: promise + the practice begins. No origin story.
- **Pattern interrupt every 3–4 minutes** (chapter card, tone shift, a question).
- **Breath cue every 60–90 s** in quiet stretches; without it retention drops
  around minute 4.
- **Chapters every 2–3 min** in the metadata — the cheapest retention lever.
- **Silent tail 5–15 min** so the file outlasts the viewer falling asleep.
- Beat windows widen with time: 5–15 s in act one, 10–30 s in act two,
  15–45 s in act three.

## 3. The look (ffmpeg recipes we use)

| Effect | Filter | Note |
|---|---|---|
| Slow push on a still | `zoompan=z='min(zoom+STEP,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=FRAMES:s=3840x2160:fps=30` | visible motion at 0 s; STEP = 0.12/frames |
| Soft bloom | `split=2[b][s];[s]gblur=sigma=24:steps=3[g];[b][g]blend=all_mode=screen:all_opacity=0.35` | depth without colour shift |
| Fine grain | `noise=c0s=6:c0f=t+u:c1s=0:c2s=0` | luma only — colour noise looks broken |
| Vignette | `vignette=angle=0.55:mode=forward` | subtle; heavy vignette reads as cheap |
| Warm grade | `curves=preset=increase_contrast,eq=saturation=1.04:gamma=1.02` | stays inside bt709 |
| Fade in | `fade=t=in:st=0:d=1.00` | 1 s, not 4 — measured +12 dB of retention at the start |
| Retro glow | `rgbashift=rh=15:bv=15:gh=-15` then blur+screen blend | dream sequences only |
| Vintage | LUT (`lut3d`) or `curves` + `noise` + slight blur | keep it off sleep content |

Rules of thumb learned:
- **Slow beats dynamic** for sleep: if you can watch the loop muted for five
  minutes without feeling restless, it works.
- **One texture at a time.** Grain + glow + vignette + LUT together looks like a
  filter pack, not a film.
- **Never fake resolution.** Effects run at native 3840x2160; upscaling a 1080p
  card is what produced the 1.7 Mbps files we deleted.

## 4. Sound design

- Bed ducked 14–16 dB under the voice (`sidechaincompress`), measured at −14 LUFS.
- Present from frame 0 — silence at the start sounds unfinished.
- One gentle change per chapter (new layer, not a new track) so the ear notices
  without being startled.
- No lyrics, no sudden tempo changes, no risers — those belong to action content.

## 5. What is implemented now

- `effects.ken_burns`, `effects.glow`, `effects.grain`, `effects.vignette`,
  `effects.warm_grade`, `effects.fade_in`, `effects.chain`, `effects.is_complex`
- tests: `scripts/test_effects.py` (string checks always; ffmpeg check when present)

Next: apply `glow` + `grain` to the opening card only, and compare `keep_60s`
against the baseline in `docs/RETENTION.md`.
