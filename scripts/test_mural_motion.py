#!/usr/bin/env python3
"""The three things that make the motion usable: cuts under 7 s, a correct output file, any aspect.

Measured 2026-12-29: one image per section meant the shot length *was* the section length (42 s on
ramakien_04), which is why the channel's long-form median keep_2min is 0 %. These cases render real
files with the same filter strings the pipeline uses, so a broken graph fails here in seconds.
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import af_mural_motion as M  # noqa: E402


def make_image(path: str, w: int, h: int) -> None:
    subprocess.run([M.ffmpeg(), "-y", "-v", "error", "-f", "lavfi",
                    "-i", f"testsrc=size={w}x{h}:rate=1:duration=1", "-frames:v", "1", path],
                   check=True, stdin=subprocess.DEVNULL)


def test_splits_long_segment_under_7s() -> int:
    shots = M.plan(22.0)
    ok = len(shots) == 4 and all(s["seconds"] <= M.MAX_SHOT_SEC + 1e-9 for s in shots)
    presets = [s["preset"] for s in shots]
    ok = ok and len(set(presets)) == len(presets)
    print(("ok   " if ok else "FAIL ") + f"22 s -> {len(shots)} shots {[round(s['seconds'],2) for s in shots]}")
    return 0 if ok else 1


def test_fast_mode_is_24fps_and_the_right_size() -> int:
    """The fast path must emit exactly what the pipeline expects: 24 fps, yuv420p, the right size."""
    d = tempfile.mkdtemp()
    img = os.path.join(d, "mural.jpg")
    make_image(img, 3840, 2160)
    out = os.path.join(d, "fast.mp4")
    r = M.render_fast(img, 21.0, out, workdir=os.path.join(d, "tf"))
    info = M.probe(out, "stream=width,height,r_frame_rate,pix_fmt").get("streams", [{}])[0]
    fps = info.get("r_frame_rate", "0/1")
    num, den = (int(x) for x in fps.split("/"))
    ok = (int(info.get("width") or 0) == M.OUT_W and int(info.get("height") or 0) == M.OUT_H
          and round(num / max(den, 1)) == M.FAST_FPS and info.get("pix_fmt") == "yuv420p"
          and abs(r["duration"] - 21.0) <= 0.3 and len(r["shots"]) == 3)
    print(("ok   " if ok else "FAIL ") + f"fast mode: {info.get('width')}x{info.get('height')} "
                                        f"{fps} {info.get('pix_fmt')} {r['duration']:.2f} s "
                                        f"{len(r['shots'])} shots")
    return 0 if ok else 1


def benchmark_60s() -> int:
    """The number that decides whether a 10-minute episode fits the runner: wall clock per 60 s."""
    import time
    d = tempfile.mkdtemp()
    img = os.path.join(d, "mural.jpg")
    make_image(img, 3840, 2160)
    t0 = time.time()
    r = M.render_fast(img, 60.0, os.path.join(d, "bench.mp4"), workdir=os.path.join(d, "tb"))
    el = time.time() - t0
    print(f"     benchmark: {el:.1f} s wall for 60 s of video ({el / 60:.2f}x realtime, "
          f"{r['workers']} workers, {len(r['shots'])} shots) -> 10 min episode ~{el / 6:.1f} min")
    return 0 if el < 180 and abs(r["duration"] - 60.0) <= 0.5 else 1


def test_output_video_matches_spec() -> int:
    d = tempfile.mkdtemp()
    img = os.path.join(d, "mural.jpg")
    make_image(img, 3840, 2160)
    out = os.path.join(d, "out.mp4")
    r = M.render(img, 22.0, out, workdir=os.path.join(d, "tmp"))
    v = M.probe(out).get("streams", [{}])[0]
    dur = r["duration"]
    ok = (int(v.get("width") or 0) == M.OUT_W and int(v.get("height") or 0) == M.OUT_H
          and abs(dur - 22.0) <= 0.3)
    print(("ok   " if ok else "FAIL ") + f"output {v.get('width')}x{v.get('height')} {dur:.2f} s "
                                        f"(want {M.OUT_W}x{M.OUT_H} 22.0+-0.3)")
    return 0 if ok else 1


def test_handles_wide_and_portrait_images() -> int:
    bad = 0
    d = tempfile.mkdtemp()
    for w, h, name in ((2400, 700, "pano"), (900, 1600, "portrait")):
        img = os.path.join(d, f"{name}.jpg")
        make_image(img, w, h)
        out = os.path.join(d, f"{name}.mp4")
        r = M.render(img, 8.0, out, workdir=os.path.join(d, f"tmp_{name}"))
        v = M.probe(out).get("streams", [{}])[0]
        ok = int(v.get("width") or 0) == M.OUT_W and int(v.get("height") or 0) == M.OUT_H
        print(("ok   " if ok else "FAIL ") + f"{name} {w}x{h} -> {v.get('width')}x{v.get('height')} "
                                            f"{r['duration']:.2f} s")
        bad += 0 if ok else 1
    return bad


def test_low_res_caps_the_zoom() -> int:
    shot = {"preset": "detail_focus", "seconds": 6.0, "focus_x": 0.3, "focus_y": 0.4}
    hi = M.filter_for(shot, src_w=3840)
    lo = M.filter_for(shot, src_w=1000)
    ok = ("1.100" in hi and "1.250" not in lo and "1.080" in lo
          and "+0.000" in lo.split("zoompan=z='")[1].split("':")[0])
    print(("ok   " if ok else "FAIL ") + "a 1000 px source caps the zoom at 1.08 and stops pushing")
    return 0 if ok else 1


def test_vignette_only_on_the_detail_shot() -> int:
    base = {"seconds": 6.0, "focus_x": 0.3, "focus_y": 0.4}
    with_v = "vignette" in M.filter_for({**base, "preset": "detail_focus"})
    without = "vignette" in M.filter_for({**base, "preset": "wide_zoom_in"})
    ok = with_v and not without
    print(("ok   " if ok else "FAIL ") + "the spotlight is only on detail_focus")
    return 0 if ok else 1


if __name__ == "__main__":
    if not M.ffmpeg_available():
        print("SKIP no ffmpeg on this box -- the render cases cannot run (install ffmpeg to run them)")
        raise SystemExit(0)
    bad = 0
    bad += test_splits_long_segment_under_7s()
    bad += test_low_res_caps_the_zoom()
    bad += test_vignette_only_on_the_detail_shot()
    bad += test_fast_mode_is_24fps_and_the_right_size()
    bad += test_output_video_matches_spec()
    bad += benchmark_60s()
    bad += test_handles_wide_and_portrait_images()
    sys.exit(1 if bad else 0)
