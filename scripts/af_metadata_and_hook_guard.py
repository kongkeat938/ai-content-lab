"""One gate for metadata and the opening line, before TTS and before upload (K, 2026-12-29).

K's list, every item blocking (exit 1):
  title over 75 characters, or a title cut mid-word
  a banned opener ("คุณมีสิทธิ์ / คุณไม่ต้อง / คุณอนุญาต" on genx, a physical instruction on dharma)
  an English slug list leaking into a Thai description ("open · body · breath")
  a link to the other channel (genx <-> dharma) or to a channel ak does not run
  a minute count in the title that disagrees with the real file (ffprobe, never the spec)
  a hook that does not use the shape the episode index asks for (genx)

`metadata_guard.check()` already knows most of these; this module escalates the ones K named
to blocking and adds the two it cannot see: the first-60-seconds opener and the hook shape.
One rule, one copy -- this file does not re-implement the checks that exist.

    python3 scripts/af_metadata_and_hook_guard.py --channel genx --spec content/ch1_shorts/scripts.json --stage tts
    python3 scripts/af_metadata_and_hook_guard.py --channel dharma --title "..." --description-file d.txt \
        --media out.mp4 --stage upload
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import hook_shapes as H  # noqa: E402
import metadata_guard as M  # noqa: E402

# Rules that block (exit 1). Everything metadata_guard raises is listed; a rule it does not
# know about (physical_opener, hook_shape) is raised here.
BLOCKING = {
    "sales_link", "cross_channel_link", "title_length", "truncated_thai", "english_slug",
    "banned_opener", "minute_mismatch", "sleep_anti_goal", "physical_opener", "hook_shape",
}

# A physical instruction is the dharma opener K banned (2026-12-29): the viewer is lying in
# bed, so "put your hand on your belly" opens a task, not a story. Relaxation belongs at the
# end of the clip. Measured on the pool: 343 Shorts open this way.
PHYSICAL = ("วางมือ", "วางฝ่ามือ", "คว่ำฝ่ามือ", "สูดลมหายใจ", "หายใจเข้าลึก", "กำหนดลมหายใจ",
            "คลายมือ", "กำมือ", "ลูบหน้าท้อง")

# 60 seconds of Thai narration, measured from the channel's own voice files: about 15
# characters per second, so the first 900 characters are the part K calls "the first 60s".
OPENING_CHARS = 900

CHANNELS = {
    "genx": {"id": "UCI6EfsgM1HNjrYarvigxyrQ", "handles": ("@tatagenxgeny", "tatagenxgeny"),
             "names": ("ตาต้า GenX", "ตาต้า GenX — ปรัชญาชีวิต")},
    "dharma": {"id": "UCM3QO5L_pmj34n1JVlbhh-w", "handles": ("@Farmmer-n9t", "Farmmer-n9t"),
               "names": ("ธรรมะข้างหมอน", "Farmmer — ธรรมะก่อนนอน")},
}

MINUTES = re.compile(r"(\d{1,3})\s*นาที")

LINK = re.compile(r"(youtube\.com/(?:channel|@|c|user)/[A-Za-z0-9_@\-]+|youtu\.be/[A-Za-z0-9_-]{6,})")


def opening_text(script: str, chars: int = OPENING_CHARS) -> str:
    """The part of the script the viewer hears inside the first minute."""
    flat = re.sub(r"\s+", "", script or "")
    return flat[:chars]


def physical_opener_problems(channel: str, script: str) -> list[tuple[str, str]]:
    if channel != "dharma":
        return []
    head = opening_text(script)
    for phrase in PHYSICAL:
        if phrase in head:
            return [("physical_opener",
                     f"'{phrase}' opens the first 60 s; relaxation belongs at the end of the clip")]
    return []


def cross_channel_problems(channel: str, description: str) -> list[tuple[str, str]]:
    """A link to a channel ak does not run, or to the sibling channel."""
    found = []
    text = description or ""
    for other, cfg in CHANNELS.items():
        if other == channel:
            continue
        for needle in (cfg["id"], *cfg["handles"], *cfg["names"]):
            if needle and needle in text:
                found.append(("cross_channel_link",
                              f"description links {other} ('{needle}') from {channel}"))
                break
    return found


def hook_problems(channel: str, hook: str, episode_index: int | None) -> list[tuple[str, str]]:
    if not hook:
        return []
    found = []
    banned = H.banned_opener(hook)
    if banned:
        found.append(("banned_opener", f"hook opens with '{banned}'"))
    if channel == "genx" and episode_index is not None:
        shape = H.shape_for(episode_index)
        if not H.matches_shape(hook, shape):
            found.append(("hook_shape",
                          f"episode {episode_index} must use '{shape['name']}' "
                          f"(needs one of {', '.join(shape['cues'])})"))
    return found


def audit(title: str, description: str = "", duration_sec: float | None = None,
          channel: str = "", script: str = "", hook: str = "",
          episode_index: int | None = None, source: str = "",
          owners: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """Every blocking problem, as (rule, detail). Empty list means the gate is open."""
    found: list[tuple[str, str]] = []
    for sev, rule, detail in M.check(title, description, duration_sec, channel, owners,
                                     source=source):
        if rule in BLOCKING:
            found.append((rule, detail))
    # K's rule is strict: the number in the title is the number ffprobe reports. The
    # one-minute tolerance in metadata_guard let a 3-second file pass behind "1 นาที"
    # (measured 2026-12-29), so this gate uses half a minute.
    if duration_sec and title:
        m = MINUTES.search(title)
        if m and abs(int(m.group(1)) - duration_sec / 60.0) > 0.5:
            found = [(r, d) for r, d in found if r != "minute_mismatch"]
            found.append(("minute_mismatch",
                          f"title says {m.group(1)} min, the file is {duration_sec / 60:.1f} min"))
    found += physical_opener_problems(channel, script)
    found += cross_channel_problems(channel, description)
    found += hook_problems(channel, hook, episode_index)
    return found


def find_binary(name: str) -> str:
    """ffprobe/ffmpeg from PATH, else from the static_ffmpeg wheel.

    `import static_ffmpeg` is not usable here: scripts/ sits first on sys.path and
    scripts/progress.py shadows the `progress` package it imports (measured 2026-12-29:
    "No module named 'progress.bar'; 'progress' is not a package"), so the wheel's own
    loader raises and the guard would call a missing binary. Search the wheel's bin
    directory directly instead.
    """
    found = shutil.which(name)
    if found:
        return found
    try:
        import glob
        import site
        roots = list(site.getsitepackages()) + [site.getusersitepackages()]
    except Exception:  # noqa: BLE001
        return name
    for base in roots:
        hits = sorted(glob.glob(os.path.join(base, "static_ffmpeg", "bin", "*", name)))
        if hits:
            return hits[0]
    return name


def ffprobe_seconds(path: str) -> float:
    """Real duration. A missing binary or an unreadable file is BLIND, never zero."""
    binary = find_binary("ffprobe")
    try:
        out = subprocess.run([binary, "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", path],
                             capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"BLIND: cannot run ffprobe ({exc})", file=sys.stderr)
        raise SystemExit(2)
    if out.returncode != 0 or not out.stdout.strip():
        print(f"BLIND: ffprobe could not read {path}", file=sys.stderr)
        raise SystemExit(2)
    return float(out.stdout.strip())


def spec_parts(spec: dict) -> tuple[str, str, str]:
    """(title, script, hook) out of a Shorts script or a long-form spec."""
    title = str(spec.get("title") or spec.get("name") or "")
    hook = str(spec.get("hook") or "")
    pieces = []
    for sec in spec.get("sections") or []:
        pieces.append(str(sec.get("text") or ""))
    for line in spec.get("narration") or spec.get("lines") or []:
        pieces.append(str(line))
    for ch in spec.get("chapters") or []:
        pieces += [str(x) for x in ch.get("narration") or ch.get("lines") or []]
    return title, "\n".join(pieces), hook


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--channel", required=True, choices=list(CHANNELS))
    ap.add_argument("--stage", default="upload", choices=["tts", "upload"])
    ap.add_argument("--spec", help="a script JSON (one object, or a list to check the newest)")
    ap.add_argument("--title", default="")
    ap.add_argument("--description", default="")
    ap.add_argument("--description-file")
    ap.add_argument("--media", help="the real file; its ffprobe duration is the only truth")
    ap.add_argument("--episode-index", type=int)
    ap.add_argument("--source", default="", help="the untruncated text the title was cut from")
    ap.add_argument("--json", action="store_true", help="print the problems as JSON")
    a = ap.parse_args(argv)

    title, description, script, hook = a.title, a.description, "", ""
    episode_index = a.episode_index
    if a.spec:
        data = json.load(open(a.spec, encoding="utf-8"))
        spec = data[-1] if isinstance(data, list) else data
        if isinstance(data, list) and episode_index is None:
            episode_index = len(data) - 1
        s_title, script, hook = spec_parts(spec)
        title = title or s_title
        description = description or str(spec.get("description") or "")
    if a.description_file:
        description = open(a.description_file, encoding="utf-8").read()

    duration = ffprobe_seconds(a.media) if a.media else None
    problems = audit(title, description, duration, a.channel, script, hook, episode_index,
                     source=a.source)

    if a.json:
        print(json.dumps([{"rule": r, "detail": d} for r, d in problems], ensure_ascii=False))
    if problems:
        for rule, detail in problems:
            print(f"REFUSED {a.channel} [{a.stage}] {rule}: {detail}")
        return 1
    tail = f", {duration / 60:.1f} min real" if duration else ""
    print(f"PASS {a.channel} [{a.stage}]: {len(title)}-char title{tail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
