#!/usr/bin/env python3
"""Build and publish vertical Shorts to a channel -- the reach engine.

Shorts are shown to people who have never seen the channel, so they are how a
small channel gets discovered. The long video is what collects the watch hours
the Partner Programme counts. So every Short this script publishes carries a link
to the long video: the funnel is Short -> long.

    python3 scripts/publish_shorts.py --dry-run
    python3 scripts/publish_shorts.py                 # build + upload what is due
    python3 scripts/publish_shorts.py --per-run 1     # cadence: one per run

It builds with scripts/make_short.py (edge-tts + ffmpeg, both free), so a CI
runner needs no prebuilt file. Double-post safety matches publish_batch.py: an
entry with a video_id is never uploaded again, and the id is written to the
manifest before anything else can fail.

Credentials: YT_CLIENT_ID, YT_CLIENT_SECRET and YT_CH2_REFRESH_TOKEN.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import metadata_guard  # noqa: E402  (same dir)
import kill_switch  # noqa: E402 -- the one STOP switch

import short_standard  # noqa: E402  -- the one place that decides pass/fail
import upload_gate  # noqa: E402  -- K's 4K / no-repeat rules

SCRIPTS = os.path.join(ROOT, "content", "ch2_shorts", "scripts.json")
MANIFEST = os.path.join(ROOT, "content", "ch2_shorts.json")
CHANNEL_ID = "UCM3QO5L_pmj34n1JVlbhh-w"
TOKEN_ENV = "YT_CH2_REFRESH_TOKEN"
LONG_URL = "https://youtu.be/F4qFHoVpEyI"
# The beds are CC0 (Openverse/Freesound), so credit is an ask, not a condition.
# The AERIS pack that stood here first was replaced on 2026-11-07: it measured as
# test tones, not music (see scripts/test_music_beds.py).
MUSIC_CREDIT = "\n\n🎵 ดนตรีประกอบ: CC0 (Openverse / Freesound)"


def _read_json(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _bed_for(ledger_path: str, sid: str) -> str | None:
    """The bed this id owns in the ledger (a cached build has no local `bed`)."""
    for name, owner in (_read_json(ledger_path).get("beds") or {}).items():
        if str(owner) == str(sid):
            return name
    return None


def art_ledger_path(channel: str) -> str:
    return os.path.join(ROOT, "content", f"art_ledger_{channel}.json")


def bed_ledger_path(channel: str) -> str:
    return os.path.join(ROOT, "content", f"bed_ledger_{channel}.json")


LONG_PLAYLIST = "PLBpZCGnd7Q5Y"   # "หลับลึกทั้งคืน — ฟังยาว"

# One rail, several channels. The body below reads these rather than the module
# constants, so adding a channel is a data change, not a code change.
# The hook marker a channel can require (kongkeat, 2026-11-10). Measured: its flat
# "concrete scene" hooks held only 13.7% mid-retention and the Shorts feed stopped
# showing the channel, while genx/dharma tension hooks (a question, a secret, a
# loss) held 62-68%. Kept as a local copy of gen_short_scripts._TENSION so the rail
# never depends on the generator import; test_pace guards the two against drift.
_TENSION = re.compile(
    r"ทำไม|ทำไมถึง|หรือเปล่า|ใช่ไหม|ความลับ|ปิดบัง|ซ่อน|ไม่เคยบอก|ไม่รู้ว่า|รู้ทีหลัง|"
    r"เพิ่งรู้|เพิ่งเข้าใจ|จากไป|จากเรา|ทิ้งไว้|ไม่บอกลา|วันสุดท้าย|ครั้งสุดท้าย|"
    r"เสียใจ|ผิดหวัง|เสียสละ|ร้องไห้|น้ำตา|ไม่มี.*อีกแล้ว|ไม่เหลือ|ไม่ทัน|สายไป|"
    r"คำโกหก|คำสัญญา|ไม่กล้า|กลั้น|อดทน")

# The knowledge genre's hook marker (ch4, 2026-11-16 pivot). A local copy of
# gen_short_scripts._CURIOSITY so the rail never depends on the generator import;
# test_pace guards the two against drift. A knowledge Short is tapped because the
# hook opens a question; a flat fact statement is held back.
_CURIOSITY = re.compile(
    r"ทำไม|เพราะอะไร|รู้ไหม|รู้หรือไม่|รู้หรือเปล่า|ความจริง|ที่แท้จริง|ความลับ|"
    r"มหัศจรรย์|เหลือเชื่อ|ไม่น่าเชื่อ|จริงหรือ|เคยสงสัย|คำตอบ")

CHANNELS = {
    "dharma": {
        "scripts": SCRIPTS, "manifest": MANIFEST, "channel_id": CHANNEL_ID,
        "token": TOKEN_ENV, "work": os.path.join(ROOT, "work", "ch2_shorts"),
        "art": os.path.join(ROOT, "assets", "art", "ch2"),
        "art_style": "dharma",
        "longform_manifest": "content/ch2_publish.json",
        "music_dir": os.path.join(ROOT, "assets", "music"),
        "mood": "calm",
        "tags": ["ธรรมะก่อนนอน", "นอนไม่หลับ", "ปล่อยวาง", "ธรรมะ", "สมาธิ",
                 "คลายเครียด", "ฟังก่อนนอน", "ธรรมะข้างหมอน", "Shorts"],
        "category": "22",
        # Hooks carrying one of these words name something the viewer can do
        # tonight, which is the shape that measured 300-570 views/day against
        # 74-173 for the restating-the-problem shape (docs/HOOKS-MEASURED.md).
        # _winning_first() publishes these ahead of the others.
        "cues": ("ลอง", "คืนนี้", "เปิดทิ้งไว้"),
        # >48 s measured a median of 8 views against 142-201 at 33-48 s (n=333).
        "prefer_short": True,
        # 7-day experiment (2026-11-28): two posts a day, while genx keeps the
        # shared ceiling of three as the control. Decision rule and baseline in
        # docs/DECISION-2026-11-28-cap-experiment.md.
        "daily_cap": 2,
        # The funnel points at the *playlist*, not only the single 120-min file:
        # the playlist is durable (it survives a deleted video) and it autoplays
        # into the next long file, so one tap earns more watch-hours than one video.
        "tail": ("\n\nฟังเวอร์ชันเต็ม {minutes} นาทีได้ที่นี่ → {long}\n"
                 f"ฟังยาว ๆ ทั้งคืน (รวมทุกตอน) → "
                 f"https://www.youtube.com/playlist?list={LONG_PLAYLIST}\n\n"
                 "#ธรรมะก่อนนอน #นอนไม่หลับ #ปล่อยวาง"),
        # The pinned comment (pin_cta_comment) -- the CTA that shows on the Shorts
        # screen. Points at the durable playlist so one tap autoplays into the next
        # long file (the conversion bridge the 2026-11-12 panel named).
        "pin_cta": ("กดติดตามไว้ ไม่พลาดธรรมะก่อนนอนทุกคืน 🔔\n"
                    f"ฟังยาว ๆ ทั้งคืน (รวมทุกตอน) → "
                    f"https://www.youtube.com/playlist?list={LONG_PLAYLIST}"),
    },
    "genx": {
        "scripts": os.path.join(ROOT, "content", "ch1_shorts", "scripts.json"),
        "manifest": os.path.join(ROOT, "content", "ch1_shorts.json"),
        "channel_id": "UCI6EfsgM1HNjrYarvigxyrQ",
        "longform_manifest": "content/ch1_publish.json",
        "token": "YT_CH1_REFRESH_TOKEN",
        "work": os.path.join(ROOT, "work", "ch1_shorts"),
        "art": os.path.join(ROOT, "assets", "art", "ch1"),
        "art_style": "genx",
        "music_dir": os.path.join(ROOT, "assets", "music"),
        "mood": "hopeful",
        "tags": ["ปรัชญาชีวิต", "ข้อคิด", "แง่คิด", "กำลังใจ", "ชีวิต", "GenX",
                 "ตาต้าGenX", "Shorts"],
        "category": "22",
        # ch1's winning shape is permission, not an instruction -- see the same
        # table. These hooks measured 310-373 views/day.
        "cues": ("มีสิทธิ์", "ไม่ต้อง", "อนุญาต"),
        "prefer_short": True,
        # genx only started producing long-form on 2026-12-02 (genx-longform.yml),
        # so the newest one goes first: the channel's 900-1,100-view Shorts are its
        # only traffic source and the long files need the first views most.
        "tail": ("\n\nฟังเวอร์ชันเต็มได้ที่นี่ → {long}\n"
                 "รวมข้อคิดปรัชญาชีวิตไว้ให้แล้ว → "
                 "https://www.youtube.com/playlist?list=PLXEV3B3DcgsU\n"
                 "ทุกตอนอยู่ในช่องเดียว → https://www.youtube.com/@tatagenxgeny\n\n"
                 "#ปรัชญาชีวิต #ข้อคิด #แง่คิด"),
        "pin_cta": ("กดติดตามตาต้า GenX ไว้ ไม่พลาดข้อคิดดี ๆ 🔔\n"
                    "รวมข้อคิดปรัชญาชีวิตไว้ให้แล้ว → "
                    "https://www.youtube.com/playlist?list=PLXEV3B3DcgsU"),
    },
    "kongkeat": {
        "scripts": os.path.join(ROOT, "content", "ch4_shorts", "scripts.json"),
        "manifest": os.path.join(ROOT, "content", "ch4_shorts.json"),
        "channel_id": "UC7gCIu4G_7QCEJ8hJ-34zoQ",
        "token": "YT_CH4_REFRESH_TOKEN",
        "work": os.path.join(ROOT, "work", "ch4_shorts"),
        "art": os.path.join(ROOT, "assets", "art", "ch4"),
        "art_style": "knowledge",
        "music_dir": os.path.join(ROOT, "assets", "music"),
        "mood": "hopeful",
        "tags": ["เกร็ดความรู้", "ความรู้รอบตัว", "วิทยาศาสตร์", "เรื่องน่ารู้", "ทำไม",
                 "สาระน่ารู้", "ความรู้ทั่วไป", "Shorts"],
        "category": "27",
        # PIVOT 2026-11-16: the channel's long-form moved to general knowledge
        # (a five-advisor panel chose the genre). The Shorts must share it -- a
        # family-story viewer does not click a knowledge long-form, so a mismatched
        # feed starves the rail. The hook must open a question ("ทำไม", "รู้ไหม"),
        # enforced by require_hook; a flat fact statement is held back.
        "cues": ("ทำไม", "รู้ไหม", "เพราะอะไร", "ความจริง", "เคยสงสัย"),
        "require_hook": _CURIOSITY,
        # ch4 experiment (2026-11-09, five-advisor panel): the channel watched to
        # the end but converted 1.79 subs/1k vs ch1's 5.38, because the subscribe
        # ask sat at the tail after the viewer had swiped. Speak it after the
        # answer's peak instead.
        "cta_mid": True,
        # The episode comes first, the playlist second. Until 2026-12-29 this tail had no
        # {long} at all, so a Shorts viewer was sent to a playlist index and never to the
        # episode the Short came from -- the tap that was supposed to earn watch-hours
        # landed on a shelf.
        "tail": ("\n\nฟังตอนเต็มได้ที่นี่ → {long}\n"
                 "รวมเกร็ดความรู้ทุกตอน → "
                 "https://www.youtube.com/playlist?list=PLU4aztRNvt28\n\n"
                 "#เกร็ดความรู้ #ความรู้รอบตัว #วิทยาศาสตร์"),
        # The pinned comment (the one CTA that shows on the Shorts screen). The
        # link is the durable playlist (it survives a deleted video), which is
        # honest: it is where the channel's long-form lives, not a "full clip" that
        # is not there (forbid_cta still bans that promise).
        "pin_cta": ("กดติดตามไว้ ไม่พลาดเกร็ดความรู้ทุกวัน 🔔\n"
                    "ฟังตอนเต็มได้ที่นี่ → {long}\n"
                    "รวมเกร็ดความรู้ต่อเนื่องทุกตอน → "
                    "https://www.youtube.com/playlist?list=PLU4aztRNvt28"),
    },
}


def review_clip(video: str, title: str, spec: dict) -> None:
    """Run scripts/watch_listen.py on a finished clip so the upload gate has a verdict to read.

    Silent on success; prints the refusal when the reviewer says no, because the gate's message
    ("nobody watched this clip") would otherwise hide the real reason.
    """
    if not os.path.exists(video):
        return
    expect = title or spec.get("topic") or spec.get("name") or ""
    cmd = [sys.executable, os.path.join(HERE, "watch_listen.py"),
           "--video", video, "--expect", expect, "--record"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        print("  watch_listen: timed out after 600s -- no verdict, the gate will hold this clip")
        return
    if r.returncode != 0:
        tail = (r.stdout + r.stderr).strip().splitlines()[-6:]
        print(f"  watch_listen: exit {r.returncode}")
        for line in tail:
            print(f"      {line}")


def paused_channels() -> set:
    """Channels whose content production is paused (content/PAUSED, one name per line).

    A pause is a business decision (measured 2026-11-12: kongkeat = +3 views/day,
    0 subs for three days, 0.5 long-form watch-hours in 28 days), so it must be
    reversible from one file and impossible to forget. Names are the CHANNELS keys
    here and the `slug`/`channel` values in the workflows.
    """
    path = os.path.join(ROOT, "content", "PAUSED")
    try:
        with open(path, encoding="utf-8") as fh:
            return {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}
    except OSError:
        return set()


def norm_title(t: str) -> str:
    """Compare titles the way a viewer sees them: no hashtags, no spacing noise."""
    return re.sub(r"\s+", " ", re.sub(r"\s*#\w+", "", t or "")).strip().lower()


def _title_of(spec_entry: dict) -> str:
    """The exact string the upload will carry (95-char hook + the #Shorts tag)."""
    return (spec_entry["hook"][:95] + " #Shorts")[:100]


def title_is_repeat(title: str, live: set[str]) -> bool:
    """True when this exact title is already on the channel."""
    return norm_title(title) in live


def refill_without_repeats(todo: list, queue: list, live: set[str]) -> tuple[list, list]:
    """Drop a repeat from this run and fill its slot from the rest of the queue.

    Refusing the whole run would leave the channel empty for the day, which reads
    as a stall; one fresh clip from further down the same order is the better
    trade. Returns (what to publish now, what was refused).
    """
    repeats = [s for s in todo if title_is_repeat(_title_of(s), live)]
    if not repeats:
        return todo, []
    refused = {s["id"] for s in repeats}
    taken = refused | {s["id"] for s in todo}
    fill = [s for s in queue if s["id"] not in taken
            and not title_is_repeat(_title_of(s), live)][:len(repeats)]
    return [s for s in todo if s["id"] not in refused] + fill, repeats


def live_titles(yt, channel_id: str, limit: int = 50) -> set[str]:
    """The titles the channel already carries, so a repeat is refused pre-upload.

    Measured 2026-11-27: 13 Shorts repeated a title that was already live (one
    title four times), against K's rule that nothing repeats. The manifest only
    knows what the rails recorded; a live read also sees a clip another uploader
    posted.
    """
    info = yt.channels().list(part="contentDetails", id=channel_id).execute()
    playlist = info["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    titles: set[str] = set()
    token = None
    while len(titles) < limit:
        r = yt.playlistItems().list(part="snippet", playlistId=playlist,
                                    maxResults=50, pageToken=token).execute()
        titles |= {norm_title(i["snippet"]["title"]) for i in r.get("items", [])}
        token = r.get("nextPageToken")
        if not token:
            break
    return titles


def access_token(spec: dict) -> str:
    cid, sec = os.environ.get("YT_CLIENT_ID"), os.environ.get("YT_CLIENT_SECRET")
    rt = os.environ.get(spec["token"])
    if not (cid and sec and rt):
        sys.exit(f"Missing credentials: need YT_CLIENT_ID, YT_CLIENT_SECRET and {spec['token']}")
    data = urllib.parse.urlencode({"client_id": cid, "client_secret": sec,
                                   "refresh_token": rt, "grant_type": "refresh_token"}).encode()
    try:
        return json.load(urllib.request.urlopen(
            "https://oauth2.googleapis.com/token", data=data, timeout=30))["access_token"]
    except urllib.error.HTTPError as exc:
        sys.exit(f"Token refresh failed: {exc.code} {exc.read().decode()[:200]}")


def load(path: str, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def save(man, path: str) -> None:
    # Two writers touch this manifest: this rail appends its own row, and
    # sync_upload_log reconciles rows for uploads it finds live. Measured 2026-12-22:
    # the publisher recorded Short 234 at 08:19:55 and the reconciler added
    # live-uMVFbFdLg2E for the same upload at 08:20:27, which turned
    # test_manifest_ids red. Deduping at the single write path closes the race for
    # both writers. Imported here because sync_upload_log imports this module.
    if isinstance(man.get("shorts"), dict):
        from sync_upload_log import dedupe
        dedupe(man)
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


LIMIT_FILE = os.path.join(ROOT, "content", "upload_limit.json")
# How long a real ceiling refusal parks the rail before it probes again.
# Shorter than the daily reset, because the reset clock is unreliable.
PROBE_HOURS = 3

# A ceiling of our own, on top of YouTube's. Measured 2026-11-07: ch4 published 37
# Shorts in about two days (the workflow is triggered on every scripts.json push,
# so each pool grow fired the rail again) and 45 of its videos now sit at zero
# views while the 17 that got a slow drip reached up to 1,088. The push trigger is
# what let the flood through, so the cap lives here where no trigger can bypass it.
DAILY_CAP = 3

# Minimum hours between two uploads on one channel. The daily cap alone still let a
# run post its two or three back to back; the burst is what the zero-view clusters
# have in common (measured 2026-11-07), so the spacing is enforced separately.
MIN_GAP_HOURS = 2.0

# The upload ledger the cap counts. Kept separate from upload_limit.json, which
# records a ceiling refusal, not a normal upload.
UPLOAD_LOG = os.path.join(ROOT, "content", "upload_log.json")


def published_on_origin(slug: str, clip_id: str) -> bool:
    """True when origin/main already records a video id for this script.

    Measured 2026-11-28 04:46 UTC: a pool-grow push and a script edit both triggered
    this rail while a manual run was in flight, so script 163 went up twice, three
    seconds apart (PLdOmK_MRG8 and K27RC5Tsehc). The local manifest said "not
    published" because the tree was behind. Reading the remote manifest right before
    building closes that window; the workflow no longer publishes on a push either.
    """
    rel = os.path.relpath(CHANNELS[slug]["manifest"], ROOT)
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT,
                       timeout=25, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out = subprocess.run(["git", "show", f"origin/main:{rel}"], cwd=ROOT,
                             capture_output=True, text=True, timeout=25,
                             stdin=subprocess.DEVNULL)
        if out.returncode != 0:
            return False
        return bool(json.loads(out.stdout)["shorts"].get(clip_id, {}).get("video_id"))
    except Exception:                              # noqa: BLE001 -- never block on the check
        return False


def daily_cap(spec: dict) -> int:
    """This channel's posts per 24 h: its own `daily_cap`, else the shared ceiling.

    Measured 2026-11-28 (era-controlled, clips posted in the same week): days with
    three posts had a median of 9.6 views/day against 16.3 on days with one or two
    (3 of 4 weeks, n=90 clips) -- i.e. the third post buys less than it costs.
    A channel under test therefore states its own number; the control keeps the
    shared ceiling, so the two arms differ by exactly this one setting.
    """
    return int(spec.get("daily_cap", DAILY_CAP))


def _ledger_keys(channel_id: str) -> list[str]:
    """Every ledger key that belongs to one channel: the id, and its slug.

    Measured 2026-11-24: `publish_motion.py` and `remake_shorts.py` call
    `note_upload(slug)`, so their uploads landed under "dharma" while the cap read
    "UCM3QO5L_...". The cap counted 0 with three dharma uploads inside 24 h, which
    is the 2026-11-07 flood shape: another rail can push a channel past DAILY_CAP.

    Measured 2026-12-15, the other direction: every rail passes the *slug* to the
    cap, and `note_upload` stamps the *id*, so reading only the key it was handed
    saw a slug list that expired on 2026-11-23 -- dharma posted four Shorts in 24 h
    against a cap of two. The caller's key is canonicalised first, so the union is
    the same whichever name the rail uses.
    """
    canon = _canonical_key(channel_id)
    keys = [canon]
    for slug, cfg in CHANNELS.items():
        if cfg["channel_id"] == canon and slug not in keys:
            keys.append(slug)
    return keys


def _canonical_key(channel_id: str) -> str:
    """The channel id, whichever key a caller passes (slug or id)."""
    for slug, cfg in CHANNELS.items():
        if channel_id in (slug, cfg["channel_id"]):
            return cfg["channel_id"]
    return channel_id


def _load_upload_log() -> dict:
    d = load(UPLOAD_LOG, {})
    if not isinstance(d, dict) or "channels" not in d:
        return {"channels": {}}
    return d


def _prune(stamps: list[str]) -> list[str]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    out = []
    for ts in stamps:
        try:
            if datetime.fromisoformat(str(ts).replace("Z", "+00:00")) > cutoff:
                out.append(ts)
        except ValueError:
            continue
    return out


def _seed_ledger(channel_id: str, manifest_path: str) -> None:
    """One-time seed of the ledger from the manifest's own commit history.

    Only runs when the ledger has no entry for the channel, so a fresh ledger
    (first run after this code lands) starts from the real recent uploads rather
    than zero -- which would otherwise let a full day's worth through at once.
    """
    log = _load_upload_log()
    if log["channels"].get(channel_id):
        return
    rel = os.path.relpath(manifest_path, ROOT)
    try:
        out = subprocess.run(["git", "-C", ROOT, "log", "--since=24 hours ago",
                              "--format=%cI", "--", rel],
                             capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return
    stamps = _prune([ln.strip() for ln in out.splitlines() if ln.strip()])
    if not stamps:
        return
    log["channels"][channel_id] = stamps
    _write_upload_log(log)


def _write_upload_log(log: dict) -> None:
    with open(UPLOAD_LOG, "w", encoding="utf-8") as fh:
        json.dump(log, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


# One post is one stamp, but two clocks write it: the rail records the moment its
# upload call returned and the reconciler records YouTube's `publishedAt`, ~1 min
# later. Measured 2026-12-23: dharma's one Short left three stamps (08:28:15 from a
# motion post, 08:46:55 and 08:47:37 for 358) and the cap read 3/2 -- so dharma
# stayed silent for 20 h with a quota it had just been given back. The rail's own
# spacing is 2 h, so a 10-minute cluster cannot hide a real second post.
DEDUPE_MINUTES = 10


def collapse_stamps(stamps) -> list[str]:
    """Keep one stamp per upload: the first of any cluster within DEDUPE_MINUTES."""
    out: list[str] = []
    last = None
    for ts in sorted(stamps, key=lambda x: str(x)):
        try:
            when = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            continue
        if last is not None and (when - last) < timedelta(minutes=DEDUPE_MINUTES):
            continue
        out.append(ts)
        last = when
    return out


def uploads_in_last_24h(channel_id: str, manifest_path: str) -> int:
    """Uploads in the last 24 hours, from the committed ledger.

    The ledger, not the manifest's git history, is the source of truth: CI checks
    out a single commit (fetch-depth 1), so counting commits saw one upload and the
    cap silently never tripped -- measured 2026-11-07, when the first capped run
    still published four Shorts. The script writes and commits the ledger itself,
    so it survives that shallow checkout.

    Every key that belongs to the channel is merged (`_ledger_keys`), because the
    motion and remake rails record under the slug; a stamp under two keys is one
    upload, so the count is the union.
    """
    _seed_ledger(channel_id, manifest_path)
    log = _load_upload_log()["channels"]
    # The union, not the sum: the same upload can be stamped under both the id and
    # the slug, and summing counted one post twice -- which is how a rail talks
    # itself past the cap.
    stamps = set()
    for key in _ledger_keys(channel_id):
        stamps.update(_prune(log.get(key, [])))
    return len(collapse_stamps(stamps))


def hours_since_last_upload(channel_id: str, manifest_path: str) -> float | None:
    """Hours since the most recent upload, or None if there is no record yet."""
    _seed_ledger(channel_id, manifest_path)
    log = _load_upload_log()["channels"]
    stamps = [s for k in _ledger_keys(channel_id) for s in _prune(log.get(k, []))]
    if not stamps:
        return None
    newest = max(datetime.fromisoformat(str(s).replace("Z", "+00:00")) for s in stamps)
    return (datetime.now(timezone.utc) - newest).total_seconds() / 3600


def note_upload(channel_id: str) -> None:
    """Record one upload in the ledger so the cap counts it on the next run."""
    channel_id = _canonical_key(channel_id)
    log = _load_upload_log()
    keep = _prune(log["channels"].get(channel_id, []))
    keep.append(datetime.now(timezone.utc).isoformat(timespec="seconds"))
    log["channels"][channel_id] = keep
    _write_upload_log(log)



def _live_privacy(spec: dict, ids: list[str]) -> dict[str, str]:
    """privacyStatus per video id, or {} when the answer cannot be read.

    Measured 2026-12-05: Short 211 went public at 18:36 with its first line
    pointing at the 90-minute video scheduled for the next evening -- a private
    link on a public Short. The funnel must check the video is live.
    """
    token_env = spec.get("token", "")
    if not (os.environ.get("YT_CLIENT_ID") and os.environ.get("YT_CLIENT_SECRET")
            and os.environ.get(token_env) and ids):
        return {}
    try:
        token = access_token(spec)
        url = "https://www.googleapis.com/youtube/v3/videos?part=status&id=" + ",".join(ids)
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=60) as fh:
            items = json.loads(fh.read().decode()).get("items", [])
        return {i["id"]: i["status"]["privacyStatus"] for i in items}
    except Exception:  # noqa: BLE001 - a spent quota must not stop an upload
        return {}


_PRIVACY_MEMO: dict[tuple, tuple[float, dict]] = {}


def _live_privacy_cached(spec: dict, ids: list[str]) -> dict:
    """`_live_privacy`, answered once per minute per manifest.

    `tail_text` is called twice for one upload (once for the check, once to build
    the description). Two live reads can disagree -- the newest long-form flips to
    public mid-run -- and the Short then carried two different links (measured
    2026-12-21: tail pointed at 0IPB7lJ3VEI, the description at DBNwBPBV2rc).
    """
    import time
    key = (spec.get("longform_manifest"), tuple(ids))
    hit = _PRIVACY_MEMO.get(key)
    if hit and time.monotonic() - hit[0] < 60:
        return hit[1]
    state = _live_privacy(spec, ids)
    _PRIVACY_MEMO[key] = (time.monotonic(), state)
    return state


def longform_target(spec: dict, privacy: dict | None = None) -> tuple[str, int] | None:
    """The newest long-form that is live right now, and its length in minutes.

    Falls back through the last few entries, because the newest one is often
    uploaded private and scheduled for 19:30 Bangkok -- a link to it is dead until
    then. `privacy` lets a caller (and the test) answer without the network.
    """
    path = spec.get("longform_manifest")
    if not path:
        return None
    try:
        vids = [v for v in _read_json(os.path.join(ROOT, path)).get("videos", [])
                if v.get("video_id") and v.get("state", "published") == "published"]
    except (OSError, ValueError, KeyError):
        return None
    if not vids:
        return None
    recent = list(reversed(vids[-5:]))
    if privacy is None:
        privacy = _live_privacy_cached(spec, [v["video_id"] for v in recent])
    for v in recent:
        state = privacy.get(v["video_id"])
        if privacy and state is None:
            continue                      # the API answered and does not know it
        if state in (None, "public"):
            secs = float(v.get("duration_sec") or 0)
            return f"https://youtu.be/{v['video_id']}", max(5, int(round(secs / 600) * 10))
    return None


def newest_longform(spec: dict) -> str:
    """URL of this channel's newest published long-form, or the fixed fallback.

    The tail pointed at one file (LONG_URL) since 2026-11-12, so every new
    long-form started cold: measured 2026-12-02, the freshest files had 25-70
    views while the Shorts carrying the link get 900-1,100 -- the door was
    opening onto a stale room. The playlist stays in the pinned comment, so the
    funnel still has a durable surface if a video is ever removed.
    """
    path = spec.get("longform_manifest")
    if path:
        try:
            vids = [v for v in _read_json(os.path.join(ROOT, path)).get("videos", [])
                    if v.get("video_id") and v.get("state", "published") == "published"]
            if vids:
                return f"https://youtu.be/{vids[-1]['video_id']}"
        except (OSError, ValueError, KeyError):
            pass
    return LONG_URL


def episode_url(record: dict | None) -> str | None:
    """The episode a Short was cut from, when the record says which one.

    A Short made from ramakien_04 must send the viewer to ramakien_04, not to whatever
    long-form happens to be newest. The record carries `long_video_id` when a cutter
    (`cut_short_from_episode.py`, `shorts_from_long.py`) knows the source.
    """
    vid = str((record or {}).get("long_video_id") or "").strip()
    if not vid or len(vid) < 6:
        return None
    return f"https://youtu.be/{vid}"


def link_target(spec: dict, record: dict | None = None,
                privacy: dict | None = None) -> tuple[str, int]:
    """The URL a Short should send its viewer to, and that episode's length in minutes.

    The episode the Short was cut from wins; only a Short that does not know its source
    falls back to the newest long-form that is live right now.
    """
    own = episode_url(record)
    if own:
        secs = float((record or {}).get("long_duration_sec") or 0)
        return own, (max(5, int(round(secs / 600) * 10)) if secs else 120)
    target = longform_target(spec, privacy)
    return target if target else (LONG_URL, 120)


def fill_links(text: str, spec: dict, record: dict | None = None,
               privacy: dict | None = None) -> str:
    url, minutes = link_target(spec, record, privacy)
    return text.replace("{minutes}", str(minutes)).replace("{long}", url)


def tail_text(spec: dict, privacy: dict | None = None, record: dict | None = None) -> str:
    """The description's link block, pointing at the episode this Short came from."""
    return fill_links(spec.get("tail", ""), spec, record, privacy)


def build_description(s: dict, spec: dict) -> str:
    """The long-form link goes on the FIRST line, not after the transcript.

    A Shorts viewer who taps "more" sees one line before scrolling, so the link
    has to be that line. The tail carries the link block followed by hashtags;
    the hashtags stay at the bottom where they read as tags, not as the ask.
    """
    links, sep, tags = tail_text(spec, record=s).partition("\n\n#")
    body = f"{s['hook']}\n\n" + "\n".join(s["lines"]) + f"\n\n{s['cta']}"
    parts = [links.strip(), body,
             MUSIC_CREDIT if spec.get("music_dir") else "",
             ("#" + tags).strip() if sep else ""]
    desc = "\n\n".join(p for p in parts if p)
    slug = "genx" if str(spec.get("token", "")).endswith("CH1_REFRESH_TOKEN") else "dharma"
    problems = metadata_guard.check(s.get("title", ""), desc, None, slug)
    if metadata_guard.refused(problems):
        for sev, rule, detail in problems:
            print(f"  metadata_guard {sev}: {rule}: {detail}", file=sys.stderr)
        print(f"REFUSED: the {slug} description fails metadata_guard -- not uploading it",
              file=sys.stderr)
        raise SystemExit(3)
    for sev, rule, detail in problems:
        print(f"  metadata_guard {sev}: {rule}: {detail}", file=sys.stderr)
    return desc


def pin_cta_comment(yt, video_id: str, spec: dict, s: dict, privacy: str) -> str | None:
    """Post the channel's call-to-action as a pinned comment under the Short.

    The subscribe/long-form ask lives in the description, which a Shorts viewer
    never opens. The comment is the one CTA surface that shows on the Shorts screen
    itself, and pinning it keeps it at the top. Measured 2026-11-12: 1.93 subs per
    1000 views (worst on the fleet) while the same Shorts get 1000+ views -- the
    bridge from a viewer to a subscriber is the missing lever, not more reach. A
    five-advisor panel named this (with the visual safe-zone) the highest-leverage
    move. The link to the *playlist* is durable (it survives a deleted video) and
    autoplays into the next long file, so one tap earns more watch-hours.

    Best-effort: a comment is a bonus, never a reason to fail an upload that has
    already succeeded, so every error is swallowed and returned as a note. Skipped
    for a non-public video (a viewer cannot see the comment until it is public).
    """
    if privacy != "public":
        return "skipped (not public yet)"
    from googleapiclient.errors import HttpError
    body = f"{s.get('cta', '').strip()}\n\n{fill_links(spec.get('pin_cta', ''), spec, s)}".strip()
    try:
        res = yt.commentThreads().insert(
            part="snippet",
            body={"snippet": {"videoId": video_id,
                              "topLevelComment": {"snippet": {"textOriginal": body[:10000]}}}},
        ).execute()
        cid = res["snippet"]["topLevelComment"]["id"]
        # best-effort pin: a failed pin still leaves the comment at the top of a new
        # video's thread, so it is not worth failing the upload over
        try:
            yt.comments().setModerationStatus(id=cid, moderationStatus="published").execute()
        except HttpError:
            pass
        return f"pinned comment {cid}"
    except HttpError as exc:
        body = ""
        try:
            body = exc.content.decode("utf-8", "ignore") if exc.content else ""
        except Exception:  # noqa: BLE001
            body = str(exc)
        if exc.status_code == 403 and ("scope" in body.lower()
                                       or "insufficient" in body.lower()):
            # Measured live 2026-11-12: the tokens carry only the `youtube` scope,
            # so comment writes 403. The one-time fix is the owner's:
            #   python3 scripts/yt_auth.py --scopes force-ssl --slug <ch>
            # then update that channel's YT_CH*_REFRESH_TOKEN secret. Until then
            # this is reported, never hidden, and never fails the upload.
            return ("comment skipped: needs the force-ssl scope "
                    "(owner: python3 scripts/yt_auth.py --scopes force-ssl)")
        return f"comment failed ({exc.status_code})"


def upload_with_resume(request, tries: int = 5) -> dict:
    """Drive a resumable upload, resuming after a dropped connection.

    Measured 2026-12-05: a genx Short died with BrokenPipeError inside
    next_chunk() after the gate had already passed, and the run was red for a
    network blip. next_chunk() is resumable, so a retry continues from the last
    acknowledged byte instead of starting the 200 MB again.
    """
    response, attempt = None, 0
    while response is None:
        try:
            _, response = request.next_chunk()
        except (BrokenPipeError, ConnectionError, TimeoutError, socket.timeout) as exc:
            attempt += 1
            if attempt > tries:
                raise
            wait = min(2 ** attempt, 30)
            print(f"  chunk lost ({exc}); resuming in {wait}s ({attempt}/{tries})",
                  file=sys.stderr)
            time.sleep(wait)
    return response


def note_upload_limit(channel_id: str, detail: str = "") -> None:
    """Park the rail for a short probe window after a real ceiling refusal.

    Keyed by channel: one channel hitting its ceiling must not make the other
    look blocked. Without this note the foreman re-dispatches the rail every tick,
    and every tick burns a run to learn the same thing.

    The window is short on purpose. The ceiling's reset is not a clock we can
    trust: measured 2026-11-04, ch2 was recorded as capped at 09:38 UTC, yet it
    accepted an upload at 04:28 the next morning, and a note set to the next
    midnight Pacific sat on 39 ready Shorts for ~19 h. So the note is a probe,
    not a sentence -- it parks the rail for PROBE_HOURS and the next run tries
    again, re-recording only if the channel really is still capped.
    """
    now = datetime.now(timezone.utc)
    midnight = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if midnight <= now:
        midnight = midnight + timedelta(days=1)
    reset = min(midnight, now + timedelta(hours=PROBE_HOURS))
    limits = load(LIMIT_FILE, {})
    if not isinstance(limits, dict) or "channels" not in limits:
        limits = {"channels": {}}
    rec = {"hit_at": now.isoformat(timespec="seconds"),
           "reset_at": reset.isoformat(timespec="seconds"),
           "probe_hours": PROBE_HOURS}
    if detail:
        rec["detail"] = detail[:200]
    limits["channels"][channel_id] = rec
    with open(LIMIT_FILE, "w", encoding="utf-8") as fh:
        json.dump(limits, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"  recorded upload limit; resets {limits['channels'][channel_id]['reset_at']}")
    commit(LIMIT_FILE, f"publish: record the daily upload limit for {channel_id}")


def _union_resolve_upload_log() -> bool:
    """Union-resolve conflict markers a stash pop left in the ledger.

    The ledger is append-only, so both sides of a conflict are real uploads and
    the merge that keeps both is the correct one. Measured 2026-11-09: a
    `pull --rebase --autostash` in remake-shorts left markers here, the next
    `git add` committed them (612f185), and every foreman run then crashed on the
    unparsable JSON. Returns True when it rewrote the file.
    """
    if not os.path.exists(UPLOAD_LOG):
        return False
    raw = open(UPLOAD_LOG, encoding="utf-8").read()
    if "<<<<<<< " not in raw:
        return False

    def fix(m):
        sides = [ln.strip().rstrip(",") for ln in
                 (m.group(1) + "\n" + m.group(2)).splitlines() if ln.strip()]
        seen, out = set(), []
        for ln in sides:
            if ln not in seen:
                seen.add(ln)
                out.append(ln)
        return ",\n".join(out)

    fixed = re.sub(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n",
                   fix, raw, flags=re.S)
    try:
        json.loads(fixed)
    except ValueError:
        return False
    with open(UPLOAD_LOG, "w", encoding="utf-8") as fh:
        fh.write(fixed)
    return True


def _deepen_if_shallow() -> None:
    """Make the checkout rebaseable before anything tries to rebase it.

    The rails check out with `fetch-depth: 1`, and `git pull --rebase` on a
    shallow clone exits 128 (no merge base). Measured 2026-11-27: three runs
    published their Short, then lost the id here, and the next audit read those
    live clips as "rogue uploads outside the rails".
    """
    try:
        r = subprocess.run(["git", "rev-parse", "--is-shallow-repository"],
                           cwd=ROOT, capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL)
        if r.stdout.strip() != "true":
            return
        subprocess.run(["git", "fetch", "--unshallow", "origin", "main"],
                       cwd=ROOT, capture_output=True, timeout=600,
                       stdin=subprocess.DEVNULL)
    except Exception:                                  # noqa: BLE001 -- best effort
        pass


def _sync_and_push(gitc: list[str], message: str, tries: int = 3) -> bool:
    """Rebase onto origin/main and push, retrying the race; True when it landed."""
    for attempt in range(1, tries + 1):
        _deepen_if_shallow()
        r = subprocess.run(gitc + ["pull", "--rebase", "origin", "main"],
                           cwd=ROOT, capture_output=True, timeout=180,
                           stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            why = (r.stderr or r.stdout or b"").decode("utf-8", "replace").strip()
            if why:
                print(f"  rebase blocked: {why.splitlines()[-1][:160]}")
            subprocess.run(["git", "rebase", "--abort"], cwd=ROOT, capture_output=True,
                           stdin=subprocess.DEVNULL)
            time.sleep(2 * attempt)
            continue
        if _union_resolve_upload_log():
            print("  resolved a conflict in the upload ledger (kept both sides)")
            subprocess.run(["git", "add", os.path.relpath(UPLOAD_LOG, ROOT)], cwd=ROOT)
            subprocess.run(gitc + ["commit", "-q", "-m", message], cwd=ROOT,
                           capture_output=True, stdin=subprocess.DEVNULL)
        if subprocess.run(["git", "push"], cwd=ROOT, capture_output=True,
                          timeout=120, stdin=subprocess.DEVNULL).returncode == 0:
            return True
        time.sleep(2 * attempt)
    return False


def commit(path: str, message: str) -> None:
    """Persist the manifest to git the moment an id is known.

    The CI runner is ephemeral: if the run dies before the workflow's commit step
    (a cancel, an upload-limit abort), an id that lives only on the runner is
    lost, and the next run re-uploads the same Short. Committing here makes the
    record survive the run it was made in.
    """
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    gitc = ["git", "-c", "user.name=openhands", "-c", "user.email=openhands@all-hands.dev"]
    try:
        subprocess.run(["git", "add", os.path.relpath(path, ROOT)], cwd=ROOT, check=True)
        # This run also wrote the art/bed/reception/upload ledgers. Leaving them
        # dirty is what made the rebase below impossible ("cannot pull with
        # rebase: You have unstaged changes", measured 2026-11-27: the in-run
        # commit failed on every run and only the workflow step saved the id),
        # and a cancelled run would lose them anyway. One clean commit avoids a
        # stash, which is the thing that used to leave conflict markers.
        subprocess.run(["git", "add", "-A", "content/"], cwd=ROOT, check=True,
                       stdin=subprocess.DEVNULL)
        # Nothing staged is the normal case for a sweep-only run; do not report it
        # as a failure (the caller prints its own "nothing to record").
        if subprocess.run(["git", "diff", "--cached", "--quiet"],
                          cwd=ROOT).returncode == 0:
            return
        subprocess.run(gitc + ["commit", "-q", "-m", message], cwd=ROOT, check=True)
        # Union-merge the append-only ledgers, so a racing job's records are kept
        # instead of leaving conflict markers that lose a live upload id.
        subprocess.run(["git", "config", "merge.unionjson.driver",
                        "python3 scripts/git_union_merge.py %O %A %B"],
                       cwd=ROOT, capture_output=True)
        # Two channel jobs run at once and both commit; without the rebase the
        # second push is rejected and its id is lost (seen 2026-11-03). A plain
        # rebase, never --autostash: the tree is clean by now, so a stash is not
        # needed and a stash pop is what used to leave conflict markers (612f185).
        if _sync_and_push(gitc, message):
            print("  manifest committed")
        else:
            print("  manifest commit failed after 3 attempts -- the id exists only "
                  "on this runner; the workflow commit step records it (a failure "
                  "there turns the job red, so this cannot pass silently)",
                  file=sys.stderr)
    except subprocess.CalledProcessError as exc:
        print(f"  manifest commit failed (will retry at the workflow step): {exc}",
              file=sys.stderr)


DURATION_CAL = os.path.join(ROOT, "content", "duration_calibration.json")


def predicted_seconds(script: dict) -> float:
    """How long this clip will run, before it is built.

    Fitted on 241 published Shorts (content/duration_calibration.json, R2=0.956):
    the spoken text is hook + lines + cta, and the voice reads it at a near
    constant rate. The fit is what lets the queue know a clip's length without
    rendering it first.
    """
    try:
        cal = json.load(open(DURATION_CAL, encoding="utf-8"))
        a, b = float(cal["intercept_sec"]), float(cal["sec_per_char"])
    except Exception:                                   # noqa: BLE001 -- never block a publish
        a, b = 5.49, 0.08369
    text = " ".join([script.get("hook", "")] + list(script.get("lines") or [])
                    + [script.get("cta", "")])
    return a + b * len(text)


def prefer_short(todo: list) -> list:
    """Spend the slots on the short end of the pool.

    Measured 2026-11-27 over 333 Shorts on both live channels, controlled for
    theme: the >48 s bucket has a median of 8 lifetime views against 142-201 at
    33-48 s, and the effect holds inside a single theme (วิธี: 0.19 vs 7.17
    views/day). A stable sort keeps the id order among equals, and the cue sort
    that runs afterwards still wins inside each length group.
    """
    return sorted(todo, key=predicted_seconds)


def winning_first(todo: list, cues) -> list:
    """Put the hooks that measured best at the front of the publish queue.

    The pool is ordered by id, so a plain drip spends its first weeks on
    whichever shape happened to be generated first. The winning shape is known
    (docs/HOOKS-MEASURED.md), so order by it: a stable sort keeps the id order
    inside each group. A channel with no cues keeps the old behaviour.

    This is the *static* default. `pace.order()` refines it with the last post's
    measured reception (good -> keep the winning shape, bad -> change it), so the
    callers use pace when it is available and fall back to this.
    """
    if not cues:
        return todo
    return sorted(todo, key=lambda s: 0 if any(c in s["hook"] for c in cues) else 1)


def hook_shape(script: dict, cues) -> str:
    """The shape label stored on each published Short: cue vs plain.

    Mirrors pace.hook_shape so the manifest records the same label the gate grades
    against. Kept local because pace is imported inside a try (the rail must run
    even when the gate cannot), and the upload path needs this label regardless.
    """
    if cues and any(c in script.get("hook", "") for c in cues):
        return "cue"
    return "plain"


def pick_bed(music_dir: str | None, sid: str, mood: str | None = None,
             ledger_path: str | None = None, claim: bool = True) -> str | None:
    """Choose a bed for a short, preferring one that matches the channel's mood.

    The owner's rule (2026-11-09) is that no two clips share a bed. The old form
    gave every Short of a channel the same mood-matched file (ch4's warm bed ran
    under all of them), which is exactly what was forbidden. So the mood still
    guides the *first* choice, but the ledger is what guarantees no repeat: a bed
    already used by another id is skipped, and only when a channel's mood-matched
    beds run out does it fall through to another mood. The same short keeps the
    same bed across rebuilds because its id is already in the ledger.
    """
    if not music_dir or not os.path.isdir(music_dir):
        return None
    prov = os.path.join(music_dir, "provenance.json")
    mood_of = {}
    if os.path.exists(prov):
        try:
            with open(prov, encoding="utf-8") as fh:
                mood_of = {b["file"]: b.get("mood") for b in json.load(fh).get("beds", [])}
        except (OSError, ValueError):
            mood_of = {}
    # Only beds that passed the music test are in the library: a stray file that
    # never made provenance must not be handed to a clip (it may not even decode).
    pool = sorted(f for f in os.listdir(music_dir)
                  if f.lower().endswith((".mp3", ".wav", ".m4a")) and f in mood_of)
    if not pool:
        pool = sorted(f for f in os.listdir(music_dir)
                      if f.lower().endswith((".mp3", ".wav", ".m4a")))
    if not pool:
        return None
    if mood:
        pool.sort(key=lambda f: 0 if mood_of.get(f) == mood else 1)
    used = {}
    if ledger_path and os.path.exists(ledger_path):
        try:
            with open(ledger_path, encoding="utf-8") as fh:
                used = json.load(fh).get("beds", {})
        except (OSError, ValueError):
            used = {}
    # K (2026-11-23): "ห้ามซ้ำ ... ดนตรี". The old `or pool` fallback handed a used
    # bed back out whenever a channel's library ran dry, which is the repeat the rule
    # forbids -- so a dry library now returns None and the caller HOLDS the clip.
    free = [f for f in pool if used.get(f, sid) == sid]
    if not free:
        print(f"  no unused bed left in {music_dir} -- holding {sid}", file=sys.stderr)
        return None
    pick = free[0]
    # A dry run must not consume a bed: measured 2026-12-01, two `--dry-run` builds
    # claimed the last two calm beds for stories that never went up, which is the
    # no-repeat pool shrinking for nothing.
    if ledger_path and claim:
        used[pick] = sid
        tmp = ledger_path + ".part"
        os.makedirs(os.path.dirname(os.path.abspath(ledger_path)), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"beds": used}, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, ledger_path)
    return os.path.join(music_dir, pick)


def main() -> int:
    kill_switch.require_running("publish_shorts")
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="dharma", choices=list(CHANNELS))
    ap.add_argument("--dry-run", action="store_true")
    # Default to a small drip, never "all". Measured 2026-11-05: a pool-grow commit
    # triggered this on push with per_run=0 and uploaded 89 Shorts in one day; that
    # day's median views collapsed to 1 (vs 206-1007 on drip days), because the
    # Shorts feed throttles a channel that floods. A missing cap is how that happens,
    # so the safe number is the default and "all" must be asked for explicitly.
    ap.add_argument("--per-run", type=int, default=1,
                    help="upload at most N per run (0 = all due; default 1)")
    ap.add_argument("--privacy", default="public", choices=["private", "unlisted", "public"])
    ap.add_argument("--work", help="override the build dir (default: per channel)")
    args = ap.parse_args()

    # K, 2027-01-02: ak runs one channel, PCSEV. The scope lives in content/CHANNELS_ACTIVE.json so a
    # retired channel cannot come back through a workflow default. Skipping is exit 0 on purpose:
    # a nightly rail that fails on a retired channel is an alarm nobody can act on.
    import channel_scope
    if not channel_scope.is_active(args.channel):
        print(f"{args.channel} is retired -- {channel_scope.why_retired(args.channel)}")
        return 0
    if args.channel in paused_channels():
        print(f"{args.channel} is paused (content/PAUSED); nothing to publish")
        return 0


    spec = CHANNELS[args.channel]
    work = args.work or spec["work"]
    scripts = load(spec["scripts"], [])
    man = load(spec["manifest"], {"channel_slug": args.channel, "channel_id": spec["channel_id"],
                                  "shorts": {}})
    if not scripts:
        sys.exit(f"no scripts at {spec['scripts']}")

    # If a previous run already hit the channel's daily upload ceiling, do not
    # build anything -- the upload cannot succeed until the reset, and a build
    # here costs minutes for nothing.
    lim = load(LIMIT_FILE, {})
    rec = (lim.get("channels", {}) if isinstance(lim, dict) else {}).get(spec["channel_id"], {})
    if (rec.get("reset_at")
            and datetime.fromisoformat(rec["reset_at"].replace("Z", "+00:00")) > datetime.now(timezone.utc)):
        print(f"channel upload limit recorded; resets {rec['reset_at']} -- nothing to do")
        return 0

    # `retired` marks a clip minted for a genre the channel has left (ch4's
    # family Shorts after the 2026-11-16 knowledge pivot). Publishing one would
    # feed a viewer a genre the long-form no longer serves, so it is skipped
    # rather than drained -- the id is never reused.
    todo = [s for s in scripts
            if not man["shorts"].get(s["id"], {}).get("video_id")
            and not s.get("retired")]
    # Hold the channel to a slow drip regardless of how often this was triggered.
    already = uploads_in_last_24h(args.channel, spec["manifest"])
    cap = daily_cap(spec)
    room = max(cap - already, 0)
    if room == 0:
        print(f"daily cap reached ({already}/{cap} in the last 24h) -- "
              "waiting, a steady drip beats a flood")
        return 0
    # K's rule (2026-11-09): wait 2-3 h between posts, and grade the last post
    # before making the next one. pace.gate owns that gate and returns the last
    # post's reception verdict; pace.order uses it to keep a winning shape or
    # change a losing one. Falls back to the static winning-first order if pace is
    # unavailable, so the rail never depends on the extra call.
    verdict, last_shape, have_pace, stalled = "unknown", None, False, False
    try:
        import pace
        have_pace = True
        rec = pace.gate(args.channel, spec["manifest"], token=access_token(spec),
                        scripts=scripts, cues=spec.get("cues"))
        if not rec["allowed"]:
            print(rec["reason"])
            return 0
        verdict, last_shape = rec["verdict"], rec["last_shape"]
        stalled = bool(rec.get("stall", {}).get("stalled"))
        print(f"  last post: {rec['reason']}")
        if stalled:
            # The feed had stopped showing this channel; this run is the changed
            # probe (a new voice), so the clip must not reuse the old build.
            print("  stalled channel: this is the changed probe -- building fresh, "
                  "new voice")
        if not args.dry_run:
            # A dry run must not move the live reception history: it did (measured
            # 2026-11-28, when a --dry-run left an uncommitted dharma.json behind and
            # the next rebase hit a conflict on rail-written state).
            rec["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            pace._write_reception(args.channel, rec)
    except Exception as exc:                       # noqa: BLE001 -- never block on the gate
        since = hours_since_last_upload(args.channel, spec["manifest"])
        if since is not None and since < MIN_GAP_HOURS:
            print(f"only {since:.1f}h since the last upload (need {MIN_GAP_HOURS}h) -- "
                  "spacing the posts out, that is what keeps the feed showing them")
            return 0
        print(f"  (pace unavailable: {exc}; using the static order)", file=sys.stderr)
    if spec.get("prefer_short"):
        before = todo
        todo = prefer_short(todo)
        long_ones = sum(1 for s in todo if predicted_seconds(s) > 48)
        if long_ones:
            print(f"  {long_ones} clip(s) predicted over 48 s are at the back of the queue "
                  f"(that bucket measured a median of 8 views)")
        if todo != before:
            print(f"  shortest first: {predicted_seconds(todo[0]):.0f} s ahead of "
                  f"{predicted_seconds(todo[-1]):.0f} s")
    todo = (pace.order(todo, spec.get("cues"), verdict, last_shape)
            if have_pace else winning_first(todo, spec.get("cues")))
    # A channel can require a hook marker (kongkeat's tension rule, 2026-11-10).
    # The pool still holds flat scripts from the old rule; the feed stopped showing
    # the channel once they ran, so the rail must not spend its slots on them.
    req = spec.get("require_hook")
    if req:
        held = [s for s in todo if not req.search(s.get("hook", ""))]
        todo = [s for s in todo if req.search(s.get("hook", ""))]
        if held:
            print(f"  holding {len(held)} clip(s) whose hook lacks the measured "
                  f"tension marker (flat scenes: the shape that got the channel withheld)")
    queue = list(todo)              # the whole ordered pool, before the per-run slice
    if args.per_run:
        todo = todo[:min(args.per_run, room)]
    done = [s["id"] for s in scripts if man["shorts"].get(s["id"], {}).get("video_id")]
    print(f"{len(todo)} to publish, {len(done)} already live, "
          f"{already}/{cap} published in the last 24h")

    if args.dry_run:
        for s in todo:
            print(f"  {s['id']}: {s['hook']}")
        return 0
    if not todo:
        print("nothing to do")
        return 0

    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    from google.oauth2.credentials import Credentials

    creds = Credentials(token=access_token(spec), refresh_token=os.environ[spec["token"]],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"],
                        client_secret=os.environ["YT_CLIENT_SECRET"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    try:
        res = yt.channels().list(part="snippet", mine=True).execute()
        got = res["items"][0]["id"]
        if got != spec["channel_id"]:
            sys.exit(f"WRONG CHANNEL: token is {got}, expected {spec['channel_id']}")
        print(f"  authorised as {res['items'][0]['snippet']['title']} ({got})")
    except HttpError as exc:
        print(f"  channel check skipped ({exc.status_code})", file=sys.stderr)

    # A repeat is refused before a byte moves. If the channel cannot be read the
    # run is BLIND (exit 2): a duplicate that ships because the check failed is
    # exactly what this gate exists to stop.
    try:
        live = live_titles(yt, spec["channel_id"])
    except Exception as exc:                            # noqa: BLE001
        spent = "quota" in str(exc).lower() or "quotaExceeded" in str(exc)
        print(f"  BLIND: cannot read the channel's titles ({type(exc).__name__})"
              + (" -- the channel's daily quota is spent; it can publish again after "
                 "the 08:00 UTC reset" if spent else "")
              + " -- refusing to publish without the duplicate check", file=sys.stderr)
        return 2
    print(f"  {len(live)} live titles loaded for the duplicate check")
    # A repeat must not cost the channel its slot: fill the run from the next
    # fresh clip in the same order. Refusing the whole run would leave the day
    # empty and look like a stall, which is a worse signal than one extra read.
    todo, repeats = refill_without_repeats(todo, queue, live)
    for s in repeats:
        print(f"  {s['id']}: skipped -- this title is already live on the channel")
    if repeats and not todo:
        print("nothing to do: every queued clip repeats a title already live")
        return 0

    rc = 0
    stale_hooks = 0
    for s in todo:
        sid = s["id"]
        title = _title_of(s)
        if title_is_repeat(title, live):
            print(f"  {sid}: HELD -- this title is already live on the channel")
            rc = 1
            continue
        if published_on_origin(args.channel, sid):
            print(f"  {sid}: SKIPPED -- another runner already published it (origin/main)")
            continue
        # Measured 2026-12-28: genx holds 362 scripts and 356 were written before the
        # hook-shape rule, so the metadata gate refused them -- but only after a full 4K
        # render, and the refusal failed the rail, so the channel posted nothing that day.
        # A script that cannot pass at this index is skipped here, before the render.
        import af_metadata_and_hook_guard as HG
        hook_bad = HG.hook_problems(args.channel, str(s.get("hook") or ""), len(scripts))
        if hook_bad:
            rule, detail = hook_bad[0]
            print(f"  {sid}: SKIPPED [{rule}] {detail}")
            stale_hooks += 1
            continue
        # Build if needed (CI has no prebuilt file). A stalled channel's clip is the
        # changed probe, so it is always rebuilt (new voice), never a cached file.
        out = os.path.join(work, sid, f"short_{sid}.mp4")
        stale = os.path.exists(out) and bool(upload_gate.resolution_problems(out, "short"))
        if stale:
            print(f"  {sid}: existing file is not 4K -- rebuilding")
        if stalled or stale or not os.path.exists(out):
            print(f"building {sid} ...")
            cmd = [sys.executable, os.path.join(HERE, "make_short.py"),
                   "--scripts", spec["scripts"], "--index", sid,
                   "--out-dir", work]
            # K, 2026-12-05: "the picture is the same cover every time, Shorts
            # too". Real footage, one shot per line, with a ledger so no two
            # clips share one. REEL=0 in the environment reverts to stills.
            if os.environ.get("REEL", "1") != "0":
                cmd += ["--reel", "--reel-theme", args.channel,
                        "--reel-ledger", os.path.join(
                            ROOT, "content", f"broll_ledger_{args.channel}.json")]
            if spec.get("art_style"):
                # One generated image per clip -- no two Shorts share a picture.
                cmd += ["--art-style", spec["art_style"],
                        "--art-dir", spec.get("art", ""),
                        "--art-ledger", art_ledger_path(args.channel)]
            elif spec.get("art") and os.path.isdir(spec["art"]):
                cmd += ["--art-dir", spec["art"]]
            bed = pick_bed(spec.get("music_dir"), sid, spec.get("mood"),
                           bed_ledger_path(args.channel))
            if bed:
                cmd += ["--music", bed]
            if spec.get("cta_mid"):
                cmd += ["--cta-mid"]
            if stalled:
                cmd += ["--probe"]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode != 0:
                print(f"  build failed: {r.stderr[-400:]}", file=sys.stderr)
                rc = 1
                continue
        if not os.path.exists(out):
            print(f"  {sid}: no output at {out}", file=sys.stderr)
            rc = 1
            continue

        # Build the 9:16 Shorts thumbnail (art if present, else the clip's own
        # frame) and enforce the minimum standard BEFORE a single byte moves.
        # K's rule (2026-11-17): aspect + thumbnail must meet the standard or the
        # Short must not upload -- including the old backlog. A build that fails is
        # held (never uploaded), and the failure is loud.
        art_path = os.path.join(work, sid, "art.jpg")
        thumb = os.path.join(work, sid, f"thumb_{sid}.jpg")
        built_thumb = os.path.join(work, sid, f"short_{sid}.jpg")
        try:
            if os.path.exists(built_thumb):
                # make_short built this from clean art or a clean shot; the
                # publish-side generator below falls back to a finished frame,
                # which carries the caption plate and would draw the hook twice.
                shutil.copyfile(built_thumb, thumb)
            elif not os.path.exists(thumb):
                cmd = [sys.executable, os.path.join(HERE, "make_short_thumbnail.py"),
                       "--hook", s["hook"], "--out", thumb]
                cmd += ["--art", art_path] if os.path.exists(art_path) else ["--video", out]
                r = subprocess.run(cmd, capture_output=True, text=True)
                if r.returncode != 0:
                    print(f"  {sid}: thumbnail build failed: {r.stderr[-300:]}", file=sys.stderr)
            ok, reasons, metrics = short_standard.verify_short(out, thumb)
        except Exception as exc:                       # noqa: BLE001 -- a missing
            ok, reasons, metrics = False, [f"standard check error: {exc}"], {}
        if not ok:
            print(f"  {sid}: HELD -- below the minimum standard, not uploading:")
            for why in reasons:
                print(f"      - {why}")
            rc = 1
            continue
        print(f"  {sid}: meets the standard {metrics}")

        # K (2026-12-03): watch and listen before anything is uploaded. The gate refuses a clip
        # with no review, and nothing used to produce one -- so the review is made here, right
        # after the build and before the gate reads it. A blind reviewer (exit 2) writes no
        # review, which the gate then refuses: it can fail open only by being skipped, and it
        # cannot be skipped from this path.
        review_clip(out, title, spec)

        # K (2026-11-23): 4K only, and nothing repeated -- picture, music, script.
        try:
            art_md5s = [upload_gate.md5_of(art_path)] if os.path.exists(art_path) else []
            bed_name = _bed_for(bed_ledger_path(args.channel), sid)
            script_ledger = os.path.join(ROOT, "content", f"script_ledger_{args.channel}.json")
            published = [(p["id"], upload_gate.script_text(p))
                         for p in scripts if p["id"] != sid and man["shorts"].get(p["id"], {}).get("video_id")]
            published += [(k, v) for k, v in upload_gate.published_texts(script_ledger)
                          if k != str(sid)]
            # K, 2026-12-03: watch and listen before upload; a refusal becomes a reason.
            if upload_gate.precheck(out, title=(s.get("hook") or "")[:100]):
                subprocess.run([sys.executable, os.path.join(HERE, "watch_listen.py"),
                                "--video", out, "--expect", (s.get("hook") or "")[:300],
                                "--record"],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
            gok, greasons = upload_gate.check(
                "short", out, md5s=art_md5s,
                art_ledger=_read_json(art_ledger_path(args.channel)),
                bed=bed_name, bed_ledger=_read_json(bed_ledger_path(args.channel)),
                sid=sid, narration=upload_gate.script_text(s), published=published,
                images=[art_path] if os.path.exists(art_path) else [])
        except Exception as exc:                       # noqa: BLE001
            gok, greasons = False, [f"upload gate error: {exc}"]
        if not gok:
            print(f"  {sid}: HELD -- K's upload rules refuse it:")
            for why in greasons:
                print(f"      - {why}")
            rc = 1
            continue
        print("  upload gate: 4K + picture/music/script are all fresh")

        description = build_description(s, spec)
        # K (2026-12-29): a Shorts upload is refused when its title, description or hook
        # breaks a rule -- before a single unit is spent.
        import af_metadata_and_hook_guard as HG
        _probs = HG.audit(title, description, None, args.channel, script=" ".join(s.get("lines") or []),
                          hook=str(s.get("hook") or ""), episode_index=len(scripts))
        if _probs:
            for _rule, _detail in _probs:
                print(f"  REFUSED [{_rule}] {_detail}")
            rc = 1
            continue
        body = {
            "snippet": {
                "title": title,
                "description": description[:5000],
                "tags": spec["tags"],
                "categoryId": spec["category"],
                "defaultLanguage": "th",
                "defaultAudioLanguage": "th",
            },
            "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": False,
                       "license": "youtube", "embeddable": True,
                       "containsSyntheticMedia": True},
        }
        print(f"uploading {sid} ({os.path.getsize(out)/1e6:.1f} MB) ...")
        try:
            request = yt.videos().insert(part="snippet,status", body=body,
                                         media_body=MediaFileUpload(out, chunksize=8 << 20,
                                                                    resumable=True))
            response = upload_with_resume(request)
        except HttpError as exc:
            text = str(exc)
            print(f"  UPLOAD FAILED: {text}", file=sys.stderr)
            # Two shapes mean the same thing: a per-channel ceiling
            # ("uploadLimitExceeded") and the project-wide daily cap ("Quota exceeded
            # for quota metric 'Video Uploads' ... per day", measured 2026-11-05).
            # Both are an expected end to the day, not a fault: stop without marking
            # the run failed, or every day looks broken and real failures hide.
            if "uploadLimitExceeded" in text or "Video Uploads per day" in text:
                print("  daily upload limit reached; stopping this run", file=sys.stderr)
                note_upload_limit(spec["channel_id"], text)
                break
            rc = 1
            continue
        vid = response["id"]
        posted_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # Set the standard thumbnail. Best-effort like the CTA comment: a quota 403
        # must not lose the upload, and set_thumbnails.py finishes it on a later run.
        thumb_set = False
        try:
            yt.thumbnails().set(videoId=vid,
                                media_body=MediaFileUpload(thumb)).execute()
            thumb_set = True
            print("  thumbnail set")
        except HttpError as exc:
            print(f"  thumbnail deferred ({exc.status_code}); set_thumbnails.py will finish it",
                  file=sys.stderr)
        # The CTA comment is best-effort and never blocks the record (which must be
        # written before anything else can fail).
        note = pin_cta_comment(yt, vid, spec, s, args.privacy)
        if note:
            print(f"  {note}")
        man["shorts"][sid] = {"video_id": vid, "url": f"https://youtu.be/{vid}",
                              "title": body["snippet"]["title"],
                              "posted_at": posted_at,
                              "cta_note": note,
                              "thumbnail": os.path.relpath(thumb, ROOT),
                              "thumbnail_set": thumb_set,
                              "shape": hook_shape(s, spec.get("cues")),
                              # The receipt states the privacy: a private upload
                              # looked identical to a public one and Short 102 sat
                              # invisible for 2 h (measured 2026-11-24).
                              "privacy": args.privacy,
                              **({"probe": True, "probe_voice": "alt"} if stalled else {})}
        save(man, spec["manifest"])   # record before anything else can fail
        # K (2026-11-23): the words are claimed for good, so this story cannot come back.
        upload_gate.record_script(os.path.join(ROOT, "content",
                                               f"script_ledger_{args.channel}.json"),
                                  sid, upload_gate.script_text(s))
        note_upload(args.channel)     # the cap counts this on the next run
        commit(spec["manifest"], f"publish({args.channel}): record Short {sid}")
        commit(UPLOAD_LOG, f"publish({args.channel}): count Short {sid} toward the daily cap")
        print(f"  live: https://youtu.be/{vid}")

    print(f"\n{len([v for v in man['shorts'].values() if v.get('video_id')])}"
          f"/{len(scripts)} shorts live")
    return rc


if __name__ == "__main__":
    sys.exit(main())
