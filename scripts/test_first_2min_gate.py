#!/usr/bin/env python3
"""The first-120 s gate must be able to FAIL, on text and on voice."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import first_2min_gate as g

fails = []


def check(ok, label, detail=""):
    print(("ok   " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        fails.append(label)


def ff() -> str:
    return g.ffmpeg_bin()


def wav(path: str, parts) -> str:
    """parts: list of (seconds, voiced?). Voiced = 220 Hz tone, unvoiced = silence."""
    filters, labels = [], []
    for i, (sec, voiced) in enumerate(parts):
        src = (f"sine=frequency=220:duration={sec}" if voiced
               else f"anullsrc=r=16000:cl=mono:d={sec}")
        filters.append(f"[{i}:a]{'volume=0.35' if voiced else 'volume=0'}[a{i}]")
        labels.append(f"[a{i}]")
    run = [ff(), "-y", "-loglevel", "error"]
    for sec, voiced in parts:
        run += ["-f", "lavfi", "-i",
                (f"sine=frequency=220:duration={sec}" if voiced
                 else f"anullsrc=r=16000:cl=mono:d={sec}")]
    if len(parts) == 1:
        graph = filters[0].replace("[a0]", "[out]")
    else:
        graph = ";".join(filters) + ";" + "".join(labels) + f"concat=n={len(parts)}:v=0:a=1[out]"
    run += ["-filter_complex", graph, "-map", "[out]", "-ar", "16000", "-ac", "1", path]
    subprocess.run(run, check=True, capture_output=True)
    return path


PROMISE = "คืนนี้เราจะปล่อยวางความเครียดที่แบกมาทั้งวัน"


def main() -> int:
    good = PROMISE + " " + "หายใจเข้าช้า ๆ " * 30
    check(not g.text_problems("ธรรมะก่อนนอน ปล่อยวางความเครียด", good),
          "a script that says the promised subject in the first sentence passes",
          str(g.text_problems("ธรรมะก่อนนอน ปล่อยวางความเครียด", good)))

    filler = "ฟังเสียงลมเบา ๆ " * 300 + PROMISE
    late = g.text_problems("ธรรมะก่อนนอน ปล่อยวางความเครียด", filler)
    check(any("first 120 s never says" in w for w in late),
          "a script that only names the subject after two minutes is refused", str(late))

    greet = "สวัสดีครับทุกท่าน " + PROMISE + " " + "หายใจช้า ๆ " * 40
    gp = g.text_problems("ธรรมะก่อนนอน ปล่อยวางความเครียด", greet)
    check(any("greeting" in w for w in gp), "a greeting instead of a promise is refused", str(gp))

    td = tempfile.mkdtemp(prefix="first2min_")
    steady = wav(os.path.join(td, "steady.wav"), [(240, True)])
    check(not g.audio_problems(steady), "a track with no hole in the opening passes",
          str(g.audio_problems(steady)))

    holed = wav(os.path.join(td, "holed.wav"), [(20, True), (2.0, False), (98, True), (120, True)])
    hp = g.audio_problems(holed)
    check(any("inside the first 120 s" in w for w in hp),
          "a 2 s hole inside the first 120 s is refused even though the file as a whole is fine", str(hp))

    empty_open = wav(os.path.join(td, "empty_open.wav"), [(60, False), (60, True), (120, True)])
    ep = g.audio_problems(empty_open)
    check(any("emptier than the rest" in w or "floor" in w for w in ep),
          "an opening much emptier than the body is refused", str(ep))

    check(g.main(["--voice", os.path.join(td, "nope.wav"), "--script", os.devnull]) == 2,
          "a missing voice track is BLIND, not a pass")
    check(g.main([]) == 2, "nothing to judge is BLIND")
    check(g.main(["--title", "ธรรมะก่อนนอน ปล่อยวางความเครียด", "--script", os.devnull]) == 2,
          "an empty script is BLIND: there is nothing to promise yet")

    print("\nFAILED" if fails else "\nOK")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
