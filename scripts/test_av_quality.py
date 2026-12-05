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


def build(path: str, bad: bool) -> None:
    """Both clips start from the same generated 4K scene, so only damage differs.

    A synthetic pattern is useless here: testsrc2 is made of hard 8-pixel edges and
    blockdetect rightly calls it blocking (189), which says nothing about our clips.
    """
    import io

    import gen_cover_image
    from PIL import Image

    with tempfile.TemporaryDirectory() as td:
        art = os.path.join(td, "art.png")
        im = Image.open(io.BytesIO(gen_cover_image.from_procedural(4242, "genx", 2160, 3840)))
        # every clip we ship carries a Thai caption; the sharpness metric watches that band
        from PIL import ImageDraw, ImageFont
        draw = ImageDraw.Draw(im)
        f = ImageFont.truetype(os.path.join(os.path.dirname(HERE), "assets", "fonts",
                                            "Kanit-Bold.ttf"), 110)
        box = [80, int(im.height * 0.70), im.width - 80, int(im.height * 0.80)]
        draw.rounded_rectangle(box, radius=24, fill=(12, 12, 14))
        draw.text((110, int(im.height * 0.715)), "ลองวางการะแล้วนั่งนิ่งอยู่กับตนเอง",
                  font=f, fill=(245, 240, 232))
        im.save(art)
        if bad:
            vf = ("gblur=sigma=6,scale=480:854,scale=2160:3840:flags=bilinear,"
                  "eq=contrast=0.6,format=yuv420p")
            af = "volume=-8dB"
            extra = ["-c:v", "libx264", "-b:v", "900k", "-c:a", "aac", "-b:a", "48k"]
        else:
            vf = ("zoompan=z='min(1+0.12*on/120,1.2)':x='(iw-iw/zoom)*on/120':"
                  "y='(ih-ih/zoom)*0.5':d=1:s=2160x3840:fps=30,format=yuv420p")
            af = "loudnorm=I=-14:TP=-1.5"
            extra = ["-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "128k"]
        cmd = [av_quality.FFMPEG, "-v", "error", "-y", "-loop", "1", "-i", art,
               "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4",
               "-vf", vf, "-af", af, *extra, "-t", "4", path]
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
    print("OK: clean passes, damaged refuses on picture and sound")
    return 0


if __name__ == "__main__":
    sys.exit(main())
