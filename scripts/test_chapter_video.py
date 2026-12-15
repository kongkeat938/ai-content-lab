#!/usr/bin/env python3
"""Guard the chapter renderer against a silent return to the one-card loop.

Measured 2026-11-07: the channel's best long-form (a 120-minute file) held an
averageViewDuration of 379 s = 5.2% of its length, because the whole two hours was
one static card drifting under the narration. The advisor panel (four camps) named
the fix: a picture that changes as the narration moves between beats. This test
locks the two properties that make that true -- one card per piece, and a picture
that is not identical from one chapter to the next -- plus the project's hard
gates (colour range, true peak), so a regression fails here instead of on YouTube.

    python3 scripts/test_chapter_video.py    # exit 0 = the picture changes per chapter

Needs ffmpeg. Renders a ~12 s fixture, so it finishes in well under a minute.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_chapter_video as mcv  # noqa: E402


def fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    sys.exit(1)


def run(cmd: list) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def check_size_advice() -> None:
    """The refusal must name a length shorter than the one it just refused.

    Measured 2026-12-14: a 95-min build projected 2.02 GB at CRF 28 and was refused
    with "at most 96 min fits -- rebuild with --minutes 96", because the advice
    re-probed the card instead of using the projection it had just computed.
    """
    fits = mcv.fits_minutes(2.02, 95 * 60)
    if fits >= 95:
        fail(f"a 95-min build refused at 2.02 GB was told {fits} min fits")
    rate_gb_per_min = 2.02 / 95
    if fits * rate_gb_per_min > mcv.RELEASE_MAX_GB:
        fail(f"the advice ({fits} min) still projects "
             f"{fits * rate_gb_per_min:.2f} GB, over the {mcv.RELEASE_MAX_GB} GB cap")
    if mcv.fits_minutes(1.0, 95 * 60) != int(95 * mcv.RELEASE_MAX_GB):
        fail("a projection under the cap must scale the length by cap/projection")
    if mcv.fits_minutes(0, 95 * 60) != 0:
        fail("a zero projection must not advise a length")
    src = open(os.path.join(HERE, "make_chapter_video.py"), encoding="utf-8").read()
    if "fits_min = fits_minutes(" not in src:
        fail("the size refusal no longer uses fits_minutes(); the advice can drift "
             "from the projection again")
    print(f"ok   the size advice is derived from the projection ({fits} min for 2.02 GB)")


def main() -> int:
    check_size_advice()
    if not shutil.which("ffmpeg"):
        print("SKIP: ffmpeg not installed")
        return 0
    tmp = tempfile.mkdtemp(prefix="chaptest_")
    try:
        info = {"out": "compilation.mp3",
                "pieces": [{"name": "01_a", "duration_sec": 3.0},
                           {"name": "02_b", "duration_sec": 3.0},
                           {"name": "03_c", "duration_sec": 3.0}],
                "cycles": 1, "duration_sec": 11.0,
                "hook": {"name": "00_hook", "duration_sec": 2.0}}
        segs = mcv.piece_boundaries(info)
        names = [n for n, _ in segs]
        if names != ["00_hook", "01_a", "02_b", "03_c"]:
            fail(f"chapter layout is {names}, expected the hook then the pieces")
        if abs(sum(d for _, d in segs) - 11.0) > 0.01:
            fail("chapter durations do not sum to the audio length")

        # A long sleep file must group pieces rather than build one card each; the
        # grouping must not lose or add time.
        long_segs = [(f"p{i:03d}", 100.0) for i in range(130)]
        grouped = mcv.coalesce(long_segs, mcv.MAX_CARDS)
        if len(grouped) > mcv.MAX_CARDS:
            fail(f"coalesce left {len(grouped)} cards, over the {mcv.MAX_CARDS} cap")
        if abs(sum(d for _, d in grouped) - sum(d for _, d in long_segs)) > 0.01:
            fail("coalesce changed the total length")
        if mcv.coalesce([("a", 1.0), ("b", 1.0)], mcv.MAX_CARDS) != [("a", 1.0), ("b", 1.0)]:
            fail("coalesce touched a file that was already under the cap")

        audio = os.path.join(tmp, "compilation.mp3")
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "sine=frequency=200:duration=11", "-c:a", "libmp3lame", audio])
        out = os.path.join(tmp, "video.mp4")
        mcv.build(audio, info, os.path.join(tmp, "images"), out,
                  "ทดสอบบท", "ทดสอบระบบบท")

        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=color_range,pix_fmt,nb_frames",
             "-of", "json", out], capture_output=True, text=True, check=True)
        st = json.loads(probe.stdout)["streams"][0]
        if st.get("color_range") != "tv":
            fail(f"colour range is {st.get('color_range')}, expected tv")
        if st.get("pix_fmt") != "yuv420p":
            fail(f"pix_fmt is {st.get('pix_fmt')}, expected yuv420p")

        peak = mcv.true_peak(out)
        if not (peak <= -2.9):
            fail(f"true peak {peak} above the -2.9 dBFS ceiling")

        # The whole point: consecutive chapters must not look the same. Sample a
        # frame from the middle of each chapter and compare the luma.
        import numpy as np
        from PIL import Image
        starts, t = [], 0.0
        for _, d in segs:
            starts.append(t + d / 2.0)
            t += d
        frames = []
        for i, s in enumerate(starts):
            png = os.path.join(tmp, f"f{i}.png")
            run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{s:.2f}",
                 "-i", out, "-frames:v", "1", png])
            frames.append(np.asarray(Image.open(png).convert("L"), dtype=float))
        diffs = [float(np.abs(frames[i] - frames[i - 1]).mean())
                 for i in range(1, len(frames))]
        if min(diffs) < 3.0:
            fail(f"chapters look near-identical (min luma diff {min(diffs):.2f}); "
                 "the one-card loop is back")
        print(f"chapter luma diffs: {[round(d, 1) for d in diffs]}")
        check_bounded_xfade(tmp, segs)
        print(f"OK: {len(segs)} chapter cards, picture changes each beat, "
              f"tv range, true peak {peak:.1f} dBFS, xfade bounded")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_bounded_xfade(tmp: str, segs: list) -> None:
    """Each pass carries at most MAX_XFADE_INPUTS 4K streams, and the picture is
    encoded exactly once.

    Measured 2026-11-28 (runner, 16 GB): 2 inputs peak at 2.1 GB, 8 at 4.6 GB --
    ~0.41 GB per extra 4K input; a 30-input chain reached 15.9 GB and died. And
    measured 2026-12-12: one 4K pass over 90 min is ~215 min at `medium`, so the
    old merge -- one pass per level, three levels -- could never finish, and every
    long rail was cancelled at the 330-min wall. This test counts the passes.
    """
    n = 8
    if n <= mcv.MAX_XFADE_INPUTS:
        fail("fixture is too small to exercise more than one pass")
    sizes = mcv.group_sizes(n, mcv.MAX_XFADE_INPUTS)
    if max(sizes) > mcv.MAX_XFADE_INPUTS:
        fail(f"a merge pass would carry {max(sizes)} streams, over the "
             f"{mcv.MAX_XFADE_INPUTS} cap")
    if sum(sizes) != n or min(sizes) < 2:
        fail(f"group sizes {sizes} do not cover {n} cards in passes of two or more")
    long_sizes = mcv.group_sizes(130, mcv.MAX_XFADE_INPUTS)
    if max(long_sizes) > mcv.MAX_XFADE_INPUTS or sum(long_sizes) != 130:
        fail("a 130-card file would still build an unbounded xfade chain")

    fade = 0.4
    clips, durs = [], []
    imgs = sorted(
        os.path.join(tmp, "images", f) for f in os.listdir(os.path.join(tmp, "images"))
        if f.lower().endswith((".jpg", ".jpeg", ".png")))
    if not imgs:
        fail("the build left no card images to cut the fixture from")
    for i in range(n):
        clip = os.path.join(tmp, f"m{i:02d}.mp4")
        length = 1.0 + (fade if i < n - 1 else 0.0)
        run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i",
             imgs[i % len(imgs)],
             "-vf", f"scale={mcv.W // 4}:{mcv.H // 4},format=yuv420p",
             "-t", f"{length:.2f}", "-r", "5", "-c:v", "libx264",
             "-preset", "veryfast", clip])
        clips.append(clip)
        durs.append(1.0)

    seen = []
    orig = mcv.run

    def record(cmd: list) -> None:
        seen.append(list(cmd))
        orig(cmd)

    mcv.run = record
    try:
        merged = mcv.merge_clips(clips, durs, fade, tmp, 20)
    finally:
        mcv.run = orig
    passes = [c.count("-i") for c in seen if "-filter_complex" in c]
    if not passes:
        fail("merge_clips ran no xfade pass at all")
    if max(passes) > mcv.MAX_XFADE_INPUTS:
        fail(f"an xfade pass used {max(passes)} inputs, over the "
             f"{mcv.MAX_XFADE_INPUTS} cap")
    if len(passes) != len(sizes):
        fail(f"{n} cards were encoded in {len(passes)} passes, not {len(sizes)} -- "
             "a timeline pass was added back")
    if not any("-f" in c and "concat" in c for c in seen):
        fail("the groups were not joined with the concat demuxer")
    got = mcv.duration(merged)
    want = sum(durs)
    if abs(got - want) > 1.5:
        fail(f"merged picture is {got:.2f}s, expected about {want:.2f}s -- a pass "
             "lost or duplicated time")

    # Prove the counter can FAIL: an explicit over-cap call must show up as such.
    seen.clear()
    mcv.run = record
    try:
        mcv.merge_clips(clips, durs, fade, tmp, 20, max_inputs=n)
    finally:
        mcv.run = orig
    neg = [c.count("-i") for c in seen if "-filter_complex" in c]
    if max(neg) <= mcv.MAX_XFADE_INPUTS:
        fail("the input counter did not see the over-cap graph it was given")
    print(f"merge passes: {passes} inputs (cap {mcv.MAX_XFADE_INPUTS}), "
          f"merged {got:.1f}s; over-cap control saw {max(neg)}")


if __name__ == "__main__":
    sys.exit(main())
