#!/usr/bin/env python3
"""Ask Google Flow Music for a song and keep it, over CDP.

Flow Music is Google's free music studio (labs.google/fx/tools/music-fx redirects to
flowmusic.app): Lyria, full-length songs, free plan with daily credits. There is no
public API, so this drives the signed-in tab the same way `cdp_gemini_image.py` drives
Gemini -- nothing is uploaded anywhere.

Two measured traps (2026-11-29):
  * a finished take never becomes an <audio> element, so waiting on one times out;
    the take is a public clip the page already fetched --
    storage.googleapis.com/producer-app-public/clips/<uuid>.m4a -- so the new URL in
    `performance.getEntriesByType('resource')` is what to wait for;
  * the chat only *designs* the track; the song exists after the "Generate" button.

A take that does not measure as music (test_music_beds.measure) is refused with a
non-zero exit -- a silent bed is worse than no bed.

    python3 scripts/flow_music.py "instrumental, 3 min, ..." out.m4a
    python3 scripts/flow_music.py --bed "..."      # -> assets/music/bed-flow-<slug>.mp3
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

from websocket import create_connection

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CDP = os.environ.get("FLOW_CDP", "http://127.0.0.1:9222")
CLIP_RE = re.compile(r"https://storage\.googleapis\.com/producer-app-public/clips/[\w-]+\.(?:m4a|mp3|wav)")


def conn():
    tabs = [t for t in json.load(urllib.request.urlopen(CDP + "/json/list", timeout=10))
            if t.get("type") == "page"]
    tabs = [t for t in tabs if "flowmusic.app" in t.get("url", "")]
    if not tabs:
        raise SystemExit("no flowmusic.app tab on CDP -- open it and sign in first")
    return create_connection(tabs[0]["webSocketDebuggerUrl"], timeout=60)


_n = [0]


def ev(c, expr):
    _n[0] += 1
    c.send(json.dumps({"id": _n[0], "method": "Runtime.evaluate",
                       "params": {"expression": expr, "returnByValue": True,
                                  "awaitPromise": True}}))
    while True:
        r = json.loads(c.recv())
        if r.get("id") == _n[0]:
            res = r.get("result", {}).get("result", {})
            return res.get("value")


def takes(c) -> set[str]:
    """Titles of finished takes: the take card is the only place with this button."""
    raw = ev(c, "JSON.stringify([...document.querySelectorAll('button')]"
                ".map(e=>e.getAttribute('aria-label')||'')"
                ".filter(a=>a.indexOf('More options for ')===0))")
    return {t[len("More options for "):] for t in json.loads(raw or "[]")}


def download_dir() -> str:
    return os.environ.get("FLOW_DOWNLOAD_DIR", os.path.expanduser("~/Downloads"))


def downloads() -> set[str]:
    d = download_dir()
    return {os.path.join(d, f) for f in os.listdir(d)} if os.path.isdir(d) else set()


def grab(c, title: str, before: set[str], timeout: float = 120.0) -> str:
    """Menu -> Download -> MP3. The menu is the only deterministic way out: a take
    is not fetched into the page until it is played, and playing is a race."""
    if not ev(c, """(()=>{const b=[...document.querySelectorAll('button')]
      .find(e=>(e.getAttribute('aria-label')||'')==='More options for ' + %s);
      if(!b) return false; b.click(); return true;})()""" % json.dumps(title)):
        raise SystemExit(f"no menu button for {title!r}")
    time.sleep(1.5)
    if not ev(c, """(()=>{const els=[...document.querySelectorAll('button,[role=menuitem],li,div')]
      .filter(e=>e.offsetParent!==null && e.innerText.trim()==='Download');
      if(!els.length) return false; els[els.length-1].click(); return true;})()"""):
        raise SystemExit("no Download item in the take menu")
    time.sleep(1.5)
    if not ev(c, """(()=>{const els=[...document.querySelectorAll('[role=menuitem],button,li,div')]
      .filter(e=>e.offsetParent!==null && e.innerText.trim()==='MP3');
      if(!els.length) return false; els[els.length-1].click(); return true;})()"""):
        raise SystemExit("no MP3 item under Download")
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(1.5)
        new = [p for p in downloads() - before if not p.endswith(".crdownload")]
        if new:
            return max(new, key=os.path.getmtime)
    raise SystemExit(f"no file appeared in {download_dir()} in {timeout:.0f}s")


def send(c, prompt: str) -> bool:
    ok = ev(c, """(()=>{const ta=[...document.querySelectorAll('textarea')].find(e=>e.offsetParent!==null);
      if(!ta) return false;
      const set=Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set;
      set.call(ta, %s); ta.dispatchEvent(new Event('input',{bubbles:true})); ta.focus();
      const b=[...document.querySelectorAll('button')].find(e=>e.getAttribute('aria-label')==='Send message');
      if(!b) return false; b.click(); return true;})()""" % json.dumps(prompt))
    return bool(ok)


def press_generate(c) -> bool:
    return bool(ev(c, """(()=>{const b=[...document.querySelectorAll('button')]
      .find(e=>e.offsetParent!==null && e.innerText.trim()==='Generate');
      if(!b) return false; b.click(); return true;})()"""))


def press_no_preference(c) -> bool:
    """The producer sometimes answers with a choice card ("Harmonium & Temple Bell |
    No Preference") instead of a take, and waits. Measured 2026-11-29: one run sat on
    that card for 300 s and produced nothing until No Preference was clicked."""
    return bool(ev(c, """(()=>{const els=[...document.querySelectorAll('button,[role=button],div')]
      .filter(e=>e.offsetParent!==null && e.innerText.trim()==='No Preference');
      if(!els.length) return false; els[els.length-1].click(); return true;})()"""))


def wait_take(c, before: set[str], timeout: float = 300.0) -> str:
    end = time.time() + timeout
    clicked = asked = False
    while time.time() < end:
        new = takes(c) - before
        if new:
            return sorted(new)[0]
        if not clicked and press_generate(c):
            clicked = True
        elif not asked and press_no_preference(c):
            asked = True
        time.sleep(3)
    raise SystemExit(f"no new take in {timeout:.0f}s (generate={clicked} answered={asked})")


def to_mp3(src: str, dst: str) -> None:
    import static_ffmpeg
    static_ffmpeg.add_paths()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src,
                    "-c:a", "libmp3lame", "-b:a", "192k", dst], check=True,
                   stdin=subprocess.DEVNULL)


def measure(path: str) -> dict:
    spec = importlib.util.spec_from_file_location(
        "tmb", os.path.join(HERE, "test_music_beds.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.measure(path)


def slug(text: str, n: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s[:n].rstrip("-") or "song")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt")
    ap.add_argument("out", nargs="?", help="output file (.m4a as downloaded)")
    ap.add_argument("--bed", action="store_true",
                    help="convert to assets/music/bed-flow-<slug>.mp3 and validate")
    ap.add_argument("--name", help="bed name (default: from the prompt)")
    ap.add_argument("--timeout", type=float, default=300.0)
    a = ap.parse_args()
    if not a.out and not a.bed:
        ap.error("give an output path or --bed")

    # scripts/progress.py shadows the `progress` package static_ffmpeg imports, so the
    # script's own directory has to be off sys.path for this import to resolve.
    saved = list(sys.path)
    sys.path[:] = [q for q in sys.path if os.path.abspath(q or ".") != HERE]
    try:
        import static_ffmpeg
        static_ffmpeg.add_paths()   # measure() shells out to ffmpeg; the pod has none on PATH
    finally:
        sys.path[:] = saved
    c = conn()
    before, files = takes(c), downloads()
    if not send(c, a.prompt):
        print("FAIL: could not type/submit the prompt (is the composer on screen?)")
        return 2
    title = wait_take(c, before, a.timeout)
    print(f"take: {title}")
    raw = grab(c, title, files)
    size = os.path.getsize(raw)
    if size < 200_000:
        print(f"FAIL: {raw} is only {size} bytes -- not a song")
        return 3
    if a.out:
        shutil.move(raw, a.out)
        raw = a.out

    if a.bed:
        dst = os.path.join(ROOT, "assets", "music", f"bed-flow-{slug(a.name or a.prompt)}.mp3")
        if raw.lower().endswith(".mp3"):
            shutil.move(raw, dst)
        else:
            to_mp3(raw, dst)
        try:
            m = measure(dst)
        except Exception as exc:
            os.remove(dst)
            print(f"FAIL: could not measure {dst}: {exc}")
            return 4
        print(f"bed: {os.path.relpath(dst, ROOT)} {json.dumps(m)}")
        if not m["is_music"]:
            os.remove(dst)
            print("FAIL: refused -- measures as a tone, not music")
            return 4
    else:
        print(f"saved {raw} ({size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
