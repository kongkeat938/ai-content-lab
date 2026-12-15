"""The long-form "4K" must carry 4K detail, and still fit the Release cap.

Measured 2026-12-05 with the owner token (videos.list fileDetails) on the live
uploads: every long-form was 3840x2160 but only 1.7-2.2 Mbps, because the card was
rendered at 1920x1080 and blown up 2x before encoding. YouTube does not offer 2160p
for that, which is K's "4K ไม่เห็นมีเลย". The card is now rendered at the video's own
size, and the CRF is chosen from a measured probe so the finished file still fits
in the 2 GB a GitHub Release allows.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import encode_budget as eb  # noqa: E402
import make_chapter_video as mcv  # noqa: E402
import make_poster  # noqa: E402
import verify_night as vn  # noqa: E402
import build_night as bn  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def main() -> int:
    check(mcv.CARD_SCALE == 2.0, f"cards are rendered at 2x the 1080p design ({mcv.CARD_SCALE})")
    check(eb.SIZE_LIMIT_GB < bn.RELEASE_MAX_GB,
          f"the size target leaves room under the Release cap ({eb.SIZE_LIMIT_GB} < {bn.RELEASE_MAX_GB})")
    check(bn.fits_release(int(1.80e9)) and not bn.fits_release(int(2.16e9)),
          "the build refuses a file that cannot be a Release asset")

    # The ladder: the lowest CRF whose projected full-length file still fits wins,
    # and the probe is not asked again.
    table = {20: 12_000_000, 21: 10_500_000, 22: 9_000_000, 23: 7_500_000,
             24: 6_000_000, 25: 5_000_000, 26: 4_000_000,
             27: 3_000_000, 28: 2_000_000}
    asked: list[int] = []

    def probe(crf):
        asked.append(crf)
        # Keyed by the ladder the module actually offers: a table missing a rung
        # fails with KeyError instead of telling anyone which rung was asked for.
        return table[crf] / 25

    # The size test now carries SIZE_SAFETY over the probe (1.05x), because a timeline
    # measured 1.03x its 6 s probe once the card moved for its whole length (2026-12-14);
    # before that the card was mostly still and the timeline came in at 0.54x.
    # 12 MB/s of probe is 2.72 GB at 5400 s, so CRF 20 does NOT fit and the ladder
    # must step down to 23 (1.70 GB) -- refusing to step down is what shipped a file
    # over the Release cap on 2026-12-13.
    crf, gb = mcv.choose_crf(probe, 5400)
    check(crf == 23 and gb <= mcv.SIZE_LIMIT_GB,
          f"5400 s steps the ladder down until the corrected file fits ({crf}, {gb:.2f} GB)")
    check(asked == [20, 21, 22, 23], f"it stops probing once the corrected file fits ({asked})")

    crf, gb = mcv.choose_crf(lambda c: 200_000, 5400)      # 1.6 Mbps -> 1.1 GB
    check(crf == 20 and gb < mcv.SIZE_LIMIT_GB, "a light file keeps the best quality")

    # A 90-min native-4K file can be over 2 GB at CRF 24 (measured 2.16 GB on
    # 2026-12-13); the ladder must continue until the file fits, or the Release
    # upload fails with HTTP 422 after a four-hour render.
    heavy = {20: 20_000_000, 21: 18_000_000, 22: 16_000_000, 23: 14_000_000,
             24: 12_000_000, 25: 8_500_000, 26: 8_000_000,
             27: 7_000_000, 28: 6_000_000}
    crf, gb = mcv.choose_crf(lambda c: heavy[c] / 25, 5400)
    check(crf == 27 and gb <= mcv.SIZE_LIMIT_GB,
          f"a heavy 90-min file steps down the ladder to fit ({crf}, {gb:.2f} GB)")

    crf, gb = mcv.choose_crf(lambda c: 99_000_000, 5400)
    check(crf == mcv.CRF_CHOICES[-1] and gb > mcv.SIZE_LIMIT_GB,
          f"an impossible budget ends on the worst CRF and reports it ({crf}, {gb:.1f} GB)")

    # The level must be measured on EVERY card. Measured 2026-12-14: four cards of
    # one style were 1298, 2684, 2831 and 3133 kbps at one CRF, so the first card
    # alone projected 1.55 GB for a file that came out 1.02 GB.
    per_card = {"card_000.jpg": 1_000_000, "card_001.jpg": 3_000_000,
                "card_002.jpg": 5_000_000}
    seen: list[tuple[str, int]] = []

    def fake_probe(card, crf, tmp, secs=6.0):
        seen.append((os.path.basename(card), crf))
        return per_card[os.path.basename(card)] * 2 ** ((mcv.BASE_CRF - crf) / 3.0)

    real_probe = mcv.probe_rate
    mcv.probe_rate = fake_probe
    try:
        rate = mcv.rate_model(list(per_card), "/tmp")
        level = rate(mcv.BASE_CRF)
        higher = rate(mcv.BASE_CRF + 3)
    finally:
        mcv.probe_rate = real_probe
    check(abs(level - 3_000_000) < 1,
          f"the level is the mean of every card ({level:.0f} B/s)")
    check(higher < level, f"a higher CRF projects fewer bytes ({higher:.0f} < {level:.0f})")
    check(all(crf == mcv.BASE_CRF for name, crf in seen if name != "card_000.jpg"),
          f"every card after the first is measured at BASE_CRF ({seen})")

    # The builder must project above the verifier's floor, with margin.
    check(eb.BUILD_FLOOR_KBPS > eb.MIN_VIDEO_KBPS,
          f"the build floor clears the gate ({eb.BUILD_FLOOR_KBPS} > {eb.MIN_VIDEO_KBPS})")

    # The refusal path must fire BEFORE the render: the 2026-12-14 build spent
    # 4.5 h and was then refused at 1187 kbps. A flat projection is injected so the
    # path is exercised without waiting for a real render.
    with tempfile.TemporaryDirectory() as tmp:
        from PIL import Image
        audio = os.path.join(tmp, "a.mp3")
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=12",
                        audio], check=True, stdin=subprocess.DEVNULL)
        imgdir = os.path.join(tmp, "img")
        os.makedirs(imgdir)
        Image.new("RGB", (mcv.W, mcv.H), (18, 22, 34)).save(
            os.path.join(imgdir, "01_open.jpg"))
        info = {"pieces": [{"name": "01_open", "duration_sec": 12.0}]}
        real_probe = mcv.probe_rate
        mcv.probe_rate = lambda card, crf, tmp, secs=6.0: 100_000   # 800 kbps
        # A flat colour card is also a still, so the motion gate would refuse it first
        # (and did, 2026-12-15). This case is about the bitrate floor, so it is opened.
        real_floor = mcv.MOTION_FLOOR
        mcv.MOTION_FLOOR = 0.0
        try:
            mcv.build(audio, info, imgdir, os.path.join(tmp, "out.mp4"), "ทดสอบ")
            refused, msg = False, ""
        except SystemExit as exc:
            msg = str(exc)
            refused = "too flat" in msg
        finally:
            mcv.probe_rate = real_probe
            mcv.MOTION_FLOOR = real_floor
        check(refused, f"a flat projection is refused before the render ({msg[:70]})")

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
