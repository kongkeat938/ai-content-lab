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
# The projection is not the file. Measured 2026-12-14 on the 94.5-min night build:
# the model projected 2187 kbps at CRF 25 and the finished file was 1187 kbps (0.54x).
# The model probes cards in isolation; the timeline adds fades and spends most of each
# card in a slow drift, which encodes far cheaper than a 6 s push. A floor check that
# trusts the raw projection therefore passes art the verifier will refuse 4.5 h later.
# 0.55 is that measurement rounded down -- when the corrected projection is under the
# floor, the build refuses in minutes instead of hours.
MODEL_SAFETY = 0.55


def kbps_of(rate_bps: float) -> float:
    """Bytes per second -> kilobits per second."""
    return rate_bps * 8 / 1000.0


def projected_gb(rate_bps: float, total_secs: float) -> float:
    return rate_bps * total_secs / 1e9
