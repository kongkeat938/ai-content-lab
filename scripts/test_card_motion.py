#!/usr/bin/env python3
"""A long-form card must visibly move, and this test says how much.

Measured 2026-12-14: the shipped 58-minute genx file was refused by the review gate
for "a still picture all through the clip" (mos 2/5) while the motion meter read
mean_diff 0.62 -- the old card pushed 18% in its first 40 s and then drifted 5% over
the rest, which is 0.17% a second and invisible. The replacement (card_motion) turns
the zoom around every 30 s and slides the crop sideways.

This test renders a real card with the builder's own expression and fails when the
result is as still as the refused file, so reverting the motion cannot pass quietly.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import av_quality  # noqa: E402
import make_chapter_video as m  # noqa: E402
import sense  # noqa: E402

FLOOR = 3.0          # measured: still card 0.3-0.6, refused build 0.62, card_motion 4-8
SECS = 30


def card(tmp: str) -> str:
    """A poster the builder really eats: the first cover the repo ships."""
    import glob
    arts = sorted(glob.glob(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "content", "covers", "*.jpg")))
    if not arts:
        raise SystemExit("no content/covers/*.jpg to measure -- the test cannot guess")
    return arts[0]


def render(src: str, chain: str, out: str) -> None:
    subprocess.run([av_quality.FFMPEG, "-nostdin", "-v", "error", "-y", "-loop", "1", "-i", src,
                    "-t", str(SECS),
                    "-vf", chain, "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", out],
                   check=True, stdin=subprocess.DEVNULL)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        src = card(tmp)
        cases = [
            # Production grades the still once and then moves it; measure that chain.
            ("card_motion(0)", f"{m.card_motion(0)},format=yuv420p", True),
            ("a held still", f"scale=3840:2160,zoompan=z='1.0':d=1:s=3840x2160:"
                             f"fps={m.FPS},format=yuv420p", False),
        ]
        bad = 0
        for name, chain, want_move in cases:
            out = os.path.join(tmp, f"{name.replace(' ', '_')}.mp4")
            render(m.graded(src, tmp) if want_move else src, chain, out)
            got = sense.movement(out, SECS)["mean_diff"]
            ok = got >= FLOOR if want_move else got < FLOOR
            print(f"{'ok  ' if ok else 'FAIL'} {name}: mean_diff {got:.2f} "
                  f"({'above' if want_move else 'below'} floor {FLOOR})")
            bad += not ok
        if bad:
            print(f"FAIL: {bad} card(s) moved the wrong way -- a still card would ship")
            return 1
    print("OK: the card moves (and a held still does not)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
