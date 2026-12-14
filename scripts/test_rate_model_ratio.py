#!/usr/bin/env python3
"""Pin MODEL_SAFETY to a measurement, because it decided whether a build runs.

The builder refuses to render when `probe kbps * MODEL_SAFETY` is under the 1800 kbps
floor. On 2026-12-14 that factor was 0.55, measured when a card pushed for 40 s and
then drifted -- the 6 s probe saw the only moving part of a mostly still card. When
the card started moving for its whole length the same probe became representative
(measured 2151 kbps probe, 2213 kbps timeline = 1.03x), so 0.55 refused a build that
would have measured 2213 kbps, and both rails died before the render.

This test renders a probe and a real two-card timeline with the builder's own chain
and fails when the two disagree by more than the factor allows, so the number cannot
drift away from the pipeline it describes.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import encode_budget as eb  # noqa: E402
import gen_cover_image as g  # noqa: E402
import make_chapter_video as m  # noqa: E402

CRF = 30
CARD_SECS = 8.0          # 16 s timeline: half a motion cycle, the cheap end of honest
LO, HI = 0.70, 1.40      # measured 1.03 on a 60 s timeline; a drift card lands at 0.54


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="ratio_")
    cards = []
    for i in range(2):
        raw = os.path.join(tmp, f"raw{i}.jpg")
        with open(raw, "wb") as fh:
            fh.write(g.from_procedural(4200 + i, "dharma", 3840, 2160, "serene night", None))
        card = os.path.join(tmp, f"card{i}.jpg")
        m.make_poster.build(raw, card, "ทดสอบ", "อัตราบิต", i, chapter="บทที่ 1",
                            index=f"{i+1:02d}", scale=m.CARD_SCALE, require_native=True)
        cards.append(card)

    probe = m.probe_rate(cards[0], CRF, tmp)
    pic = m.merge_clips(cards, [CARD_SECS, CARD_SECS], m.XFADE, tmp, CRF,
                        zooms=[f"{m.card_motion(i)},{m.CARD_GRADE}" for i in range(2)])
    timeline = os.path.getsize(pic) / m.duration(pic)
    ratio = timeline / probe
    print(f"probe {eb.kbps_of(probe):.0f} kbps, timeline {eb.kbps_of(timeline):.0f} kbps, "
          f"ratio {ratio:.2f} (band {LO}-{HI}), MODEL_SAFETY {eb.MODEL_SAFETY}")

    fails = []
    if not LO <= ratio <= HI:
        fails.append(f"the probe and the timeline disagree: {ratio:.2f} is outside "
                     f"{LO}-{HI}; MODEL_SAFETY {eb.MODEL_SAFETY} no longer describes "
                     f"the pipeline -- re-measure it")
    if eb.MODEL_SAFETY > ratio:
        fails.append(f"MODEL_SAFETY {eb.MODEL_SAFETY} is above the measured {ratio:.2f}, "
                     f"so the floor test would pass art the timeline cannot carry")
    # Not more than 20% under: a 16 s sample swings (1.03 on 60 s, 1.11 here), so the
    # factor only has to sit inside that noise, under the measurement and close to it.
    if eb.MODEL_SAFETY < ratio * 0.8:
        fails.append(f"MODEL_SAFETY {eb.MODEL_SAFETY} is far under the measured "
                     f"{ratio:.2f}, so the floor test refuses builds that would pass")
    for f in fails:
        print("FAIL:", f)
    if fails:
        return 1
    print("OK: the rate model matches the timeline it projects")
    return 0


if __name__ == "__main__":
    sys.exit(main())
