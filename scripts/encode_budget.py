#!/usr/bin/env python3
"""The numbers both the builder and the verifier must agree on.

Measured 2026-12-14: a 94.5-minute night build chose CRF 25 from a 12-second probe
of the FIRST card, which projected 1.55 GB. The finished file was 1.02 GB
(1187 kbps) and `verify_night` refused it -- "the picture has no detail" -- after
4.5 h. The first card was not the timeline: four cards of the same style measured
1298, 2684, 2831 and 3133 kbps at one CRF, a 2.4x spread, so one card cannot stand
for 29.

Two rules follow, and this module holds the numbers so they cannot drift apart:

  * the builder measures EVERY card (the level) and one card per CRF (the curve)
    before it renders, and refuses in minutes if the picture cannot clear the
    floor -- not hours later;
  * the floor itself lives here, so `verify_night` and the builders read one value.
"""
from __future__ import annotations

AUDIO_KBPS = 256          # the build muxes AAC 256k
# The verifier's floor: below this a 4K file is an upscale, not detail.
MIN_VIDEO_KBPS = 1500.0
# What the builder must project before it spends hours: the gate floor plus margin.
BUILD_FLOOR_KBPS = 1800.0
SIZE_LIMIT_GB = 1.80      # aim here; the GitHub Release hard cap is 1.95
# The projection is not the file, and how far off it is depends on the motion.
# Measured 2026-12-14, two ways:
#   * with the OLD card (18% push in 40 s, then a 5% drift): the 6 s probe said
#     2187 kbps at CRF 25 and the 94.5-min file came out at 1187 kbps -- 0.54x. The
#     probe spent its six seconds in the only moving part of a card that was mostly
#     a still.
#   * with card_motion (a 35% zoom reversing every 30 s, so the whole card moves):
#     probe 2151 kbps, a real two-card timeline 2213 kbps -- 1.03x.
# So the factor is now ~1 and 0.95 is that measurement with a margin. Leaving 0.55
# would refuse every build the new motion makes possible: 2151 x 0.55 = 1183 kbps,
# under the 1800 floor, for a timeline that actually measures 2213.
MODEL_SAFETY = 0.95
# The other direction: a file that lands ABOVE the projection is a file the Release
# refuses (HTTP 422 at the upload, five hours in). The timeline measured 1.03x the
# probe, so the size test carries 5% over the projection while the floor test keeps
# the 0.95 margin -- the two gates now differ on purpose instead of by accident.
SIZE_SAFETY = 1.05


def kbps_of(rate_bps: float) -> float:
    """Bytes per second -> kilobits per second."""
    return rate_bps * 8 / 1000.0


def projected_gb(rate_bps: float, total_secs: float) -> float:
    return rate_bps * total_secs / 1e9


# The CRF ladder the builders walk, flattest last. Every card is slow-moving art, so
# a longer file needs a flatter encode -- but CRF alone stops helping around 30.
CRF_LADDER = (20, 22, 24, 26, 28, 30)
CAPPED_CRF = 26


def cap_kbps(total_secs: float) -> float:
    """The video bitrate that fills SIZE_LIMIT_GB over `total_secs`."""
    return SIZE_LIMIT_GB * 1e9 * 8 / total_secs / 1000.0


def plan(probe, total_secs: float):
    """Pick the encode: `probe(crf, cap_kbps_or_None) -> projected GB`.

    Returns `(crf, cap_kbps_or_None, projected_gb)`. Steps the CRF ladder until the
    file fits the Release; when even the flattest CRF overshoots (measured 2026-12-24:
    26.3 min at CRF 20 = 1.75 GB, so a 90-min card projects ~6 GB), hold the bitrate at
    what the budget allows instead of rendering a file the upload refuses hours later.
    """
    for crf in CRF_LADDER:
        projected = probe(crf, None)
        if projected <= SIZE_LIMIT_GB:
            return crf, None, projected
    cap = cap_kbps(total_secs)
    projected = probe(CAPPED_CRF, cap)
    if projected > SIZE_LIMIT_GB:
        raise SystemExit(
            f"even capped at {cap:.0f} kbps the file projects {projected:.2f} GB, over "
            f"the {SIZE_LIMIT_GB:.2f} GB a Release accepts -- shorten the target")
    return CAPPED_CRF, cap, projected
