"""Effect graphs must be valid before they reach a render."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import effects as fx  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def balanced(graph: str) -> bool:
    depth = 0
    for ch in graph:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def main() -> int:
    kb = fx.ken_burns(3840, 2160, 30, 12.0)
    check(kb.startswith("zoompan="), "ken_burns builds a zoompan")
    check("s=3840x2160" in kb and "fps=30" in kb, "ken_burns carries the 4K frame and fps")
    m = re.search(r"zoom\+([0-9.]+)", kb)
    check(bool(m) and float(m.group(1)) > 0, "ken_burns actually moves (step > 0)")

    g = fx.glow()
    check(balanced(g), "glow has balanced stream labels")
    check("gblur" in g and "blend" in g, "glow blurs and blends back")

    check("c1s=0" in fx.grain(), "grain stays on the luma channel")
    check(fx.vignette().startswith("vignette="), "vignette builds")
    check(fx.fade_in(1.0) == "fade=t=in:st=0:d=1.00", "fade_in defaults to one second")

    simple = fx.chain(fx.warm_grade(), fx.grain(), fx.vignette())
    check("," in simple and "[" not in simple, "chain joins simple filters with commas")
    check(fx.is_complex(g) and not fx.is_complex(simple), "complex graphs are detected")

    ff = shutil.which("ffmpeg")
    if not ff:
        print("skip: no ffmpeg here, the graphs were only string-checked")
    else:
        for name, graph in (("simple", simple), ("glow", g)):
            cmd = [ff, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=1",
                   "-vf", graph, "-f", "null", "-"]
            rc = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL).returncode
            check(rc == 0, f"ffmpeg accepts the {name} graph")

    print()
    if FAILS:
        print(f"FAILED ({len(FAILS)})")
        return 1
    print("PASS: the effect graphs are sound")
    return 0


if __name__ == "__main__":
    sys.exit(main())
