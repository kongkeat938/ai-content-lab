#!/usr/bin/env python3
"""The objective meter must pass a clean 4K clip and refuse a damaged one.

A threshold that has only ever seen the clip it was tuned on proves nothing: the 720p
gate that passed a 4K bar for a day is the cautionary tale. This builds both clips,
measures both, and fails if the meter cannot tell them apart.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import av_quality  # noqa: E402


def _art(td: str) -> str:
    """The same generated 4K scene for every clip, so only the damage differs.

    A synthetic pattern is useless here: testsrc2 is made of hard 8-pixel edges and
    blockdetect rightly calls it blocking (189), which says nothing about our clips.
    """
    import io

    import gen_cover_image
    from PIL import Image, ImageDraw, ImageFont

    art = os.path.join(td, "art.png")
    im = Image.open(io.BytesIO(gen_cover_image.from_procedural(4242, "genx", 2160, 3840)))
    # every clip we ship carries a Thai caption; the sharpness metric watches that band
    draw = ImageDraw.Draw(im)
    f = ImageFont.truetype(os.path.join(os.path.dirname(HERE), "assets", "fonts",
                                        "Kanit-Bold.ttf"), 110)
    box = [80, int(im.height * 0.70), im.width - 80, int(im.height * 0.80)]
    draw.rounded_rectangle(box, radius=24, fill=(12, 12, 14))
    draw.text((110, int(im.height * 0.715)), "ลองวางการะแล้วนั่งนิ่งอยู่กับตนเอง",
              font=f, fill=(245, 240, 232))
    im.save(art)
    return art


BAD_VF = ("gblur=sigma=6,scale=480:854,scale=2160:3840:flags=bilinear,"
          "eq=contrast=0.6")
GOOD_VF = ("zoompan=z='min(1+0.12*on/120,1.2)':x='(iw-iw/zoom)*on/120':"
           "y='(ih-ih/zoom)*0.5':d=1:s=2160x3840:fps=30")


def build(path: str, bad: bool) -> None:
    with tempfile.TemporaryDirectory() as td:
        art = _art(td)
        vf = BAD_VF + ",format=yuv420p" if bad else GOOD_VF + ",format=yuv420p"
        af = "volume=-8dB" if bad else "loudnorm=I=-14:TP=-1.5"
        extra = (["-c:v", "libx264", "-b:v", "900k", "-c:a", "aac", "-b:a", "48k"]
                 if bad else
                 ["-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "128k"])
        cmd = [av_quality.FFMPEG, "-v", "error", "-y", "-loop", "1", "-i", art,
               "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4",
               "-vf", vf, "-af", af, *extra, "-t", "4", path]
        subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)


def build_window(path: str, start: float, end: float, total: float = 20.0) -> None:
    """One clean encode whose picture is banded only between `start` and `end`.

    A single pass, so the only thing that varies along the timeline is the damage:
    joining pre-encoded segments with -c copy was measured to repeat the clean one.
    """
    with tempfile.TemporaryDirectory() as td:
        art = _art(td)
        fc = (f"[0:v]{GOOD_VF}[base];[1:v]{BAD_VF},format=yuv420p[band];"
              f"[base][band]overlay=enable='between(t,{start},{end})',"
              f"format=yuv420p[out]")
        cmd = [av_quality.FFMPEG, "-v", "error", "-y",
               "-loop", "1", "-t", f"{total}", "-i", art,
               "-loop", "1", "-t", f"{total}", "-i", art,
               "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={total}",
               "-filter_complex", fc, "-map", "[out]", "-map", "2:a",
               "-af", "loudnorm=I=-14:TP=-1.5",
               "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "128k",
               "-t", f"{total}", path]
        subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        good = os.path.join(td, "good.mp4")
        bad = os.path.join(td, "bad.mp4")
        build(good, bad=False)
        build(bad, bad=True)
        g = av_quality.measure(good)
        b = av_quality.measure(bad)
        # CI runs Ubuntu's ffmpeg, which has no libvmaf: the proxy must separate the two
        # clips on its own, or every upload on that machine would read as BLIND.
        gb = av_quality.banding_plateau(good, 2)
        bb = av_quality.banding_plateau(bad, 2)

        # One banded card must not condemn a clip, but a banded picture must. Measured
        # 2026-12-14: a 58-min build refused for "87% of the sky" reads 16% at 1800 s
        # and 50% at 600 s, so the midpoint frame alone decided the verdict.
        one_bad = os.path.join(td, "one_bad.mp4")
        build_window(one_bad, 8.0, 12.0)
        all_bad = os.path.join(td, "all_bad.mp4")
        build_window(all_bad, 0.0, 20.0)
        # The proxy is only the measurement when libvmaf is missing (CI's ffmpeg), so
        # measure the proxy itself: on a machine with CAMBI this path must still work.
        d1 = av_quality.probe(one_bad)["duration"]
        d2 = av_quality.probe(all_bad)["duration"]
        ob_samples = av_quality.banding_samples(one_bad, d1)
        ab_samples = av_quality.banding_samples(all_bad, d2)
        mid_bad = av_quality.banding_plateau(one_bad, d1 / 2)

    print("good:", g["verdict"], {k: g.get(k) for k in ("blockiness", "blur", "cambi",
                                                        "sharpness", "lufs")})
    print("bad :", b["verdict"], {k: b.get(k) for k in ("blockiness", "blur", "cambi",
                                                        "sharpness", "lufs")})
    problems = []
    if g["verdict"] != "PASS":
        problems.append(f"a clean clip was not passed: {g['refusals'] or g['unmeasured']}")
    if b["verdict"] != "REFUSE":
        problems.append(f"a damaged clip was not refused ({b['verdict']})")
    else:
        text = " ".join(b["refusals"])
        # "soft" is left out on purpose: blurdetect reports nothing on a clip that is
        # completely static, and a meter with no number must read as BLIND, not as soft.
        for want in ("banding", "loudness", "crisp"):
            if want not in text:
                problems.append(f"the refusal never mentioned {want}: {text[:200]}")
    # Still frames: a moving shot scores none, a held card scores one long hold. Measured
    # 2026-12-16 on three shipped 90-minute builds: 8, 12 and 24 stills in the first
    # 120 s. The detector must separate the two fixtures or the gate proves nothing.
    if g["freezes_120s"] is None:
        problems.append("the still-frame detector could not measure a clean clip (BLIND)")
    elif g["freezes_120s"] > av_quality.MAX_FREEZES:
        problems.append(f"a moving clip was called a slideshow ({g['freezes_120s']} stills)")
    if b["max_freeze_s"] is None:
        problems.append("the still-frame detector could not measure the held card (BLIND)")
    elif b["max_freeze_s"] <= av_quality.MAX_FREEZE_SECONDS:
        problems.append(f"a held card was not seen as a still ({b['max_freeze_s']:.1f} s)")
    if problems:
        print("FAILED")
        for p in problems:
            print("  " + p)
        return 1
    print(f"banding proxy: clean {gb:.2f} / damaged {bb:.2f} (limit {av_quality.MAX_BANDING})")
    if gb is None or bb is None:
        print("FAILED: the banding proxy could not measure")
        return 1
    if not (gb <= av_quality.MAX_BANDING < bb):
        print("FAILED: the banding proxy does not separate a clean clip from a banded one")
        return 1
    print(f"banding proxy: clean {gb:.2f} / damaged {bb:.2f} (limit {av_quality.MAX_BANDING})")

    import statistics
    ob_med = statistics.median(ob_samples) if ob_samples else None
    ab_med = statistics.median(ab_samples) if ab_samples else None
    print(f"one banded card: median {ob_med} over {len(ob_samples)} samples "
          f"(midpoint frame alone {mid_bad})")
    if len(ob_samples) != 5:
        print("FAILED: the meter did not sample the clip at five points")
        return 1
    if mid_bad is None or not mid_bad > av_quality.MAX_BANDING:
        print("FAILED: the midpoint frame is not banded, so this case proves nothing")
        return 1
    if ob_med is None or not ob_med <= av_quality.MAX_BANDING:
        print("FAILED: one banded card still condemns the whole clip")
        return 1
    if ab_med is None or not ab_med > av_quality.MAX_BANDING:
        print(f"FAILED: a banded picture is not refused (median {ab_med})")
        return 1
    print("OK: clean passes, damaged refuses on picture and sound, one banded card does not")
    return 0


if __name__ == "__main__":
    sys.exit(main())
