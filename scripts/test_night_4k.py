"""The long-form "4K" must carry 4K detail, and still fit the Release cap.

Measured 2026-12-05 with the owner token (videos.list fileDetails) on the live
uploads: every long-form was 3840x2160 but only 1.7-2.2 Mbps, because the card was
rendered at 1920x1080 and blown up 2x before encoding. YouTube does not offer 2160p
for that, which is K's "4K ไม่เห็นมีเลย". The card is now rendered at the video's own
size, and the CRF is chosen from a measured probe so the finished file still fits
in the 2 GB a GitHub Release allows.
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import make_chapter_video as mcv  # noqa: E402
import make_poster  # noqa: E402
import build_night as bn  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def main() -> int:
    check(mcv.CARD_SCALE == 2.0, f"cards are rendered at 2x the 1080p design ({mcv.CARD_SCALE})")
    check(mcv.SIZE_LIMIT_GB < 2.0,
          f"the size limit leaves room under the 2 GB Release cap ({mcv.SIZE_LIMIT_GB})")
    check(mcv.CRF_CHOICES[-1] >= 28,
          f"the ladder reaches a CRF that can fit a 90-min 4K file ({mcv.CRF_CHOICES[-1]})")
    check(bn.fits_release(int(1.80e9)) and not bn.fits_release(int(2.16e9)),
          "the build refuses a file that cannot be a Release asset")

    # The lowest CRF that fits wins, and the probe is not asked again.
    asked = []

    def probe(crf):
        asked.append(crf)
        # One step per CRF the ladder actually offers: the ladder is
        # CRF_CHOICES, and a table missing a rung fails with KeyError instead of
        # telling anyone which rung was asked for.
        return {20: 12_000_000, 21: 10_500_000, 22: 9_000_000, 23: 7_500_000,
                24: 6_000_000, 25: 5_000_000, 26: 4_000_000,
                27: 3_000_000, 28: 2_000_000}[crf] / 25

    crf, gb = mcv.choose_crf(probe, 5400)
    check(crf == 23 and gb <= mcv.SIZE_LIMIT_GB,
          f"5400 s picks the lowest CRF that fits ({crf}, {gb:.2f} GB)")
    check(asked == [20, 21, 22, 23], f"it stops probing once the file fits ({asked})")

    crf, gb = mcv.choose_crf(lambda c: 200_000, 5400)      # 1.6 Mbps -> 1.1 GB
    check(crf == 20 and gb < mcv.SIZE_LIMIT_GB, "a light file keeps the best quality")

    # A 90-min native-4K file can be over 2 GB at CRF 24 (measured 2.16 GB on
    # 2026-12-13); the ladder must continue until the file fits, or the Release
    # upload fails with HTTP 422 after a four-hour render.
    def heavy(crf):
        return {20: 20_000_000, 21: 18_000_000, 22: 16_000_000, 23: 14_000_000,
                24: 12_000_000, 25: 8_500_000, 26: 8_000_000,
                27: 7_000_000, 28: 6_000_000}[crf] / 25

    crf, gb = mcv.choose_crf(heavy, 5400)
    check(crf == 26 and gb <= mcv.SIZE_LIMIT_GB,
          f"a heavy 90-min file steps past CRF 24 to fit ({crf}, {gb:.2f} GB)")

    # A file that never fits still returns a decision instead of looping forever.
    crf, gb = mcv.choose_crf(lambda c: 99_000_000, 5400)
    check(crf == mcv.CRF_CHOICES[-1] and gb > mcv.SIZE_LIMIT_GB,
          f"an impossible budget ends on the worst CRF and reports it ({crf}, {gb:.1f} GB)")

    # A card built at the video's own size is a real 4K image, not an upscale.
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "card.jpg")
        make_poster.build("assets/images/img00_00.jpg", out,
                          "ธรรมะก่อนนอน 90 นาที หลับลึกถึงเช้า", "", 3,
                          scale=mcv.CARD_SCALE)
        from PIL import Image
        size = Image.open(out).size
        check(size == (mcv.W, mcv.H), f"the card is {size}, the video's own size")

        # The still must be as big as the card. A 1280x720 still blown up to 4K is
        # the defect the bitrate gate used to catch only after a 3.5 h encode
        # (measured 2026-12-12), so the refusal has to happen before any frame.
        small = os.path.join(tmp, "small.jpg")
        Image.new("RGB", (1280, 720), (20, 30, 50)).save(small)
        try:
            make_poster.build(small, os.path.join(tmp, "bad.jpg"), "ทดสอบ", "", 3,
                              scale=mcv.CARD_SCALE, require_native=True)
            refused = False
        except SystemExit as exc:
            refused = "upscale" in str(exc)
        check(refused, "a 1280x720 still is refused for a 4K card")

        big = os.path.join(tmp, "big.jpg")
        Image.new("RGB", (mcv.W, mcv.H), (20, 30, 50)).save(big)
        ok = os.path.join(tmp, "native.jpg")
        make_poster.build(big, ok, "ทดสอบ", "", 3, scale=mcv.CARD_SCALE,
                          require_native=True)
        check(Image.open(ok).size == (mcv.W, mcv.H),
              "a native 4K still builds a 4K card")

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)} failure(s))")
        return 1
    print("PASS: long-form cards are native 4K and the file fits the Release")
    return 0


if __name__ == "__main__":
    sys.exit(main())
