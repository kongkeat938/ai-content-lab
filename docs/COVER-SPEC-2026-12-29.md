# Cover spec — genx + dharma (K, 2026-12-29)

Single owner: this file is the only copy of the image-generation prompts and the cover
layout rules. The code that enforces them is `scripts/cover_compose.py`
(guard `scripts/test_cover_compose.py`). Backgrounds come from
`scripts/gen_cover_image.py`; PCSEV keeps its own poster card in
`scripts/make_cover_youtube.py` — do not merge the two.

## Rules that the code enforces (measured, not stylistic)

| Rule | Value | Why |
|---|---|---|
| Size | 1280×720, JPEG | what the upload accepts without a re-encode |
| File size | < 2 MB | larger covers get re-encoded by YouTube |
| Duration badge | keep the bottom-right **220×100** free of text | the badge is painted over the cover |
| Padding | **60 px** minimum on every edge | the phone app crops the edges |
| Text side | left half, over a left→right dark gradient (0.78 → 0) | Thai text must read on any still |
| Words | genx **4–6**, dharma **3–5** | a cover is read in ~1 second on a phone |
| Font | genx `Kanit-Bold.ttf`, dharma `Prompt-Bold.ttf` (both already in `assets/fonts/`) | legible when shrunk in a feed |
| Colour | genx white + one amber highlight `#F59E0B`; dharma warm cream `#FEF3C7` / `#FDE68A` | a sleep channel must not glare in a dark room |
| Variants | two per long-form (A text-forward, B image-forward) | YouTube's Test & Compare needs two |

## genx — cinematic still, subject right, text left

```
Cinematic medium shot of {SCENE_SUBJECT}, looking slightly away in deep reflection, warm
amber lamp light on the right side contrasting with deep slate blue shadows.
Composition: subject positioned strictly on the right third of the frame, leaving a clean,
dark, out-of-focus negative space on the left half for text overlay.
Style: photorealistic, 35mm film grain, shallow depth of field, moody urban warmth,
emotional storytelling, high contrast, 16:9 aspect ratio.
Negative: text, watermark, letters, typography, logo, bright white background, crowded,
cartoon, anime, cluttered left side.
```

`{SCENE_SUBJECT}` examples that keep the composition clause intact: *a thoughtful Thai person
in their mid-40s alone at a quiet wooden table*, *a steaming cup of coffee on an empty office
desk at night*, *a person looking out of a rain-streaked car window at city lights*.

## dharma — candle, lotus, rain; low-key so a dark room stays comfortable

```
Serene, peaceful minimalist composition: a softly glowing warm candle beside a single lotus
on a dark wooden surface, gentle rain on a blurred window behind it with soft moonlight.
Composition: the glowing elements sit on the right side, leaving a smooth, dark, uncluttered
negative space on the left half for text overlay.
Style: calm, meditative, warm gold and deep brown, soothing, gentle bokeh, eye-friendly
low-key lighting, 16:9, photorealistic.
Negative: text, watermark, letters, typography, bright harsh light, neon, crowded, scary,
horror, cluttered left side.
```

## Usage

```bash
python3 scripts/gen_cover_image.py --style candle --seed 7 --w 1600 --h 900 --out /tmp/bg.jpg
python3 scripts/cover_compose.py --bg /tmp/bg.jpg --channel dharma \
    --line "วางลงเถอะ" --line "คืนนี้พักใจ" --out /tmp/cover_A.jpg --variant A
python3 scripts/cover_compose.py --bg /tmp/bg.jpg --channel dharma \
    --line "วางลงเถอะ" --line "คืนนี้พักใจ" --out /tmp/cover_B.jpg --variant B
```

Exit codes: `0` written, `2` BLIND (font/background missing), `3` refused (word budget).

## Status (honest)

- Enforced and tested: size, 2 MB, dark-left, badge corner empty, word budget — 9 checks,
  and the gradient check was proven to fail by removing the gradient (3 FAIL).
- **Not yet wired to a rail:** today a human/agent runs the two commands above; the automatic
  path (`gen_cover_image` → `cover_compose` → `thumbnails.set`, 50 units each) is the next
  cycle and is not claimed here.
- A/B: generate both variants now; uploading the second as a Test & Compare variant is a
  Studio action (not in the Data API).
