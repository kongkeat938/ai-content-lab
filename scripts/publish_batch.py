#!/usr/bin/env python3
"""Upload ready videos to a channel from a manifest -- no browser, no human.

This is the rail that turns a finished, verified render into a live video. It is
built to run on a CI runner, where the pod's problems (a recycled login, a
10,000-unit daily quota shared with every other call) do not apply to a fresh
day's upload quota.

    python3 scripts/publish_batch.py --dry-run       # show what it would post
    python3 scripts/publish_batch.py                 # upload every 'ready' entry
    python3 scripts/publish_batch.py --only night_120
    python3 scripts/publish_batch.py --privacy private   # override for a test

Double-post safety: an entry with a `video_id` is never uploaded again, and the
manifest is written back the moment an upload returns an id. `videos.insert` has
its own daily quota (100/day) separate from the read endpoints, so a spent
read-quota does not block publishing -- but it does block the thumbnail step,
which is best-effort and never fatal.

Credentials: YT_CLIENT_ID, YT_CLIENT_SECRET and YT_<SLUG>_REFRESH_TOKEN, exactly
like scripts/set_thumbnails.py and publish_youtube.py.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# A deferral is a decision, not a failure: the one-a-day floor and YouTube's upload cap both
# come back at a known time. The drain needs to tell those apart from a quota 403 or a broken
# upload, because a floor that holds a row until tomorrow must not paint the rail red every
# three hours -- and a real block must not hide behind a green run.
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_WAITING = 3

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import kill_switch  # noqa: E402 -- the one STOP switch
import upload_gate  # noqa: E402 -- watch and listen before upload
import yt_duration  # noqa: E402 -- one duration parser for the whole repo

MANIFEST = os.path.join(ROOT, "content", "ch2_publish.json")
TOKEN_ENV = {
    "dharma": "YT_CH2_REFRESH_TOKEN",
    "genx": "YT_CH1_REFRESH_TOKEN",
    "aeris-music": "YT_CH3_REFRESH_TOKEN",
    "kongkeat-story": "YT_CH4_REFRESH_TOKEN",
}
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube"]


def clean_description(text: str, limit: int = 5000) -> str:
    """Make a description YouTube will accept.

    Measured 2026-12-22: a Commons `artist` field arrived as `<a rel="nofollow"
    class="external text" href=...>` and videos.insert answered 400
    "invalidDescription" after a 45-minute build -- YouTube refuses `<` and `>`
    anywhere in the description. The limit is 5,000 UTF-16 units, not characters,
    so an emoji costs two.
    """
    t = html.unescape(re.sub(r"<[^>]*>", "", str(text or "")))
    t = t.replace("<", "").replace(">", "")
    while len(t.encode("utf-16-le")) // 2 > limit:
        t = t[:-1]
    return t


def access_token(slug: str) -> str:
    cid = os.environ.get("YT_CLIENT_ID")
    sec = os.environ.get("YT_CLIENT_SECRET")
    var = TOKEN_ENV.get(slug, f"YT_{slug.upper().replace('-', '_')}_REFRESH_TOKEN")
    rt = os.environ.get(var)
    if not (cid and sec and rt):
        sys.exit(f"Missing credentials: need YT_CLIENT_ID, YT_CLIENT_SECRET and {var}")
    data = urllib.parse.urlencode({
        "client_id": cid, "client_secret": sec,
        "refresh_token": rt, "grant_type": "refresh_token"}).encode()
    try:
        return json.load(urllib.request.urlopen(
            "https://oauth2.googleapis.com/token", data=data, timeout=30))["access_token"]
    except urllib.error.HTTPError as exc:
        sys.exit(f"Token refresh failed for {slug} ({var}): {exc.code} {exc.read().decode()[:200]}")


def next_slot(man: dict, now=None) -> str:
    """The next 19:30 Bangkok (12:30 UTC) that no entry is already scheduled for.

    Measured 2026-11-30: two dharma long-forms went public in the same minute,
    because one run scheduled every due entry at the same slot. A slot is a
    scarce resource -- one video a day is the cadence -- so the slot moves to the
    next free day whenever an entry already claims it.
    """
    from datetime import datetime, timedelta, timezone
    now = now or datetime.now(timezone.utc)
    # Every entry that still carries a slot holds it -- including one whose video is
    # already public, because the manifest cannot tell "live now" from "waiting for
    # 19:30" (both store privacy=public). Only a withdrawn entry gives its day back.
    # Measured 2026-12-19: keying on privacy=public handed r204's own 12-19 slot to
    # the next upload, the same-minute collision this function exists to prevent.
    used = {v.get("publish_at") for v in man.get("videos", [])
            if v.get("publish_at") and v.get("state") != "withdrawn"}
    day = now.date()
    while True:
        slot = datetime(day.year, day.month, day.day, 12, 30, tzinfo=timezone.utc)
        iso = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
        if slot > now and iso not in used:
            return iso
        day += timedelta(days=1)


def dead_ids(man: dict, live_secs: dict) -> list:
    """Entries that record a video_id the channel does not hold.

    Measured 2026-12-15: ch1_auto_202651_g139 recorded N_EMtzKZNc4 as published, and
    `videos.list` for that id returned nothing on genx -- a 90-minute build that was
    never live, kept out of the queue by its own "published" state. A duration mismatch
    needs a live video to compare against; a missing one needs this check.
    """
    return [(v.get("key"), v["video_id"]) for v in man.get("videos", [])
            if v.get("video_id") and v["video_id"] not in live_secs]


def duration_mismatches(man: dict, live_secs: dict, tol: float = 5.0) -> list:
    """Entries whose recorded video_id is a different, shorter/longer video.

    Measured 2026-12-02: night_dharma_01 recorded video_id QbVcMb8-DlI with
    duration_sec 5934.9, but that id is a 30-minute upload from 2026-11-08 -- the
    98.9-minute file was never uploaded, and the manifest said "published". A
    video_id is only proof if the live video is the one the entry describes.
    """
    out = []
    for v in man.get("videos", []):
        vid, want = v.get("video_id"), v.get("duration_sec")
        got = live_secs.get(vid) if vid else None
        # duration_sec is the length the entry ASKED for, not the length the builder produced, and
        # the builder overshoots (measured 2026-12-05: 90 planned -> 126 live, 20 -> 39.7). So the
        # only signature of "this video_id is a different, older upload" is a live video MATERIALLY
        # SHORTER than the entry: a longer one is the builder doing its job. A symmetric tolerance
        # made every successful publish red and printed "that file was never uploaded" about files
        # that had just uploaded.
        if want and got is not None and got < want - max(tol * 12, 0.25 * want):
            out.append((v.get("key"), vid, float(want), float(got)))
    return out


# `held` is a human decision to stop a file, not a transient failure. It was missing here
# until 2026-12-29, so a held row with no `held_attempts` was retried on every run: download
# 1.5 GB, re-review, same refusal -- the loop the 2026-12-14 note describes, under another name.
TERMINAL_STATES = ("blocked", "abandoned", "retired", "missing_source", "superseded", "held")
HELD_MAX_ATTEMPTS = int(os.environ.get("AF_HELD_MAX_ATTEMPTS", "2"))


def hold_entry(v: dict, reasons: list[str]) -> bool:
    """Record a review refusal on the manifest entry. True when it is the first one.

    The reasons are stored, not just printed: a hold is a decision about the FILE, so
    the next run must be able to see it without re-downloading 1.5 GB to find out.
    """
    first = int(v.get("held_attempts") or 0) == 0
    v["held_attempts"] = int(v.get("held_attempts") or 0) + 1
    v["state"] = "held_unwatched"
    v["held_reason"] = "; ".join(reasons)[:400]
    return first


def retire_exhausted(man: dict) -> list[str]:
    """Mark entries whose holds used every retry as blocked; return their keys.

    `_publishable` already refuses them, but without this they stay `held_unwatched`
    for ever, so health reads them as DUE and nothing says out loud that the only way
    forward is a fresh render (measured 2026-12-14: night_auto_202650_r174 held twice,
    still reported DUE 20 h later while the rail could never upload it).
    """
    retired = []
    for v in man.get("videos", []):
        if v.get("state") != "held_unwatched":
            continue
        if int(v.get("held_attempts") or 0) < HELD_MAX_ATTEMPTS:
            continue
        reason = (v.get("held_reason") or "no reason recorded").strip()
        v["state"] = "blocked"
        v["blocked_reason"] = (f"held {v['held_attempts']}x: {reason[:300]} -- "
                               f"needs a fresh render, not another upload")
        retired.append(v.get("key", "?"))
    return retired


def upload_order(vids: list[dict]) -> list[dict]:
    """Publishable rows, fresh renders ahead of review retries.

    A `ready` row has a file nobody has argued with yet; a `held_unwatched` retry is a
    guess that costs a 1.5 GB download before the gate answers. Measured 2026-12-29:
    nine renders from before the 2026-12-22 voice bed were held for an 8 kHz audio
    band and sat at the head of the list, so a day that had two ready rows still opened
    by downloading a file the reviewer had already refused twice.
    """
    return sorted((v for v in vids if _publishable(v)),
                  key=lambda v: 0 if v.get("state") == "ready" else 1)


def _publishable(v: dict) -> bool:
    """An entry the rail may upload now.

    A terminal state means the decision was already made; retrying it every run turns
    one missing file into a rail that fails three times a day (2026-12-03: an
    "abandoned" entry kept a release URL for a 120-minute build that had been cancelled
    at the job wall, so every run downloaded a 404 and died).
    """
    if v.get("video_id") or v.get("state") in TERMINAL_STATES or not _due(v):
        return False
    # A review hold is a decision, not a transient failure. The batch retried a held
    # 1.5 GB entry every 20 minutes -- download, re-review, same refusal -- which kept
    # the dharma job red for nine runs on 2026-12-14. One retry covers a rebuilt file;
    # after that the entry waits for its producer, not for the clock.
    if v.get("state") == "held_unwatched" and int(v.get("held_attempts") or 0) >= HELD_MAX_ATTEMPTS:
        return False
    return True


def over_daily_cap(already: int, max_per_day: int) -> bool:
    """Is the channel's own daily floor already used up?

    Pulled out of `main` so the boundary is testable without an API call: the floor is a
    count we read from the channel and from our own manifest, and an off-by-one here either
    posts two long-forms in one Bangkok day or silently stops posting at all.
    """
    return already >= max_per_day


def _due(v: dict) -> bool:
    """False while a video is deliberately held for cadence (not_before in the future)."""
    nb = v.get("not_before")
    if not nb:
        return True
    from datetime import datetime, timezone
    try:
        when = datetime.fromisoformat(nb.replace("Z", "+00:00"))
    except ValueError:
        return True
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) >= when


LOCKED_STATES = ("published",)


def merge(current: dict, incoming: dict) -> dict:
    """Let a stale writer update its own key without undoing a successful upload.

    Measured 2026-12-22: the pcsev rail uploaded ramakien_10 and recorded the id, then a
    local run holding an older copy wrote `held_unwatched` over the same entry -- the
    manifest said "ready" for a public video, and the next tick would have uploaded it a
    second time. `published` is terminal and a `video_id` is never dropped: a writer that
    did not see the upload cannot erase it.
    """
    old = {v.get("key"): v for v in current.get("videos", []) if v.get("key")}
    for v in incoming.get("videos", []):
        prev = old.get(v.get("key"))
        if not prev:
            continue
        if prev.get("video_id") and not v.get("video_id"):
            v["video_id"] = prev["video_id"]
        if prev.get("state") in LOCKED_STATES and v.get("state") not in LOCKED_STATES:
            v["state"] = prev["state"]
            for k in ("posted_at", "video_url_live", "privacy"):
                if prev.get(k) and not v.get(k):
                    v[k] = prev[k]
    return incoming


def _newest_copy(path: str) -> dict | None:
    """The file on disk, or origin/main's copy if that one is further ahead."""
    best = None
    if os.path.exists(path):
        try:
            best = json.load(open(path, encoding="utf-8"))
        except ValueError:
            best = None
    rel = os.path.relpath(path, ROOT)
    out = subprocess.run(["git", "show", f"origin/main:{rel}"], cwd=ROOT,
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if out.returncode == 0:
        try:
            remote = json.loads(out.stdout)
        except ValueError:
            remote = None
        if remote and len(remote.get("videos", [])) >= len((best or {}).get("videos", [])):
            best = remote
    return best


def save(man: dict, path: str) -> None:
    current = _newest_copy(path)
    if current:
        man = merge(current, man)
    indent = 2
    if os.path.exists(path):
        head = open(path, encoding="utf-8").read(400)
        indent = 1 if head.startswith("{\n ") and not head.startswith("{\n  ") else 2
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=indent)
        fh.write("\n")
    os.replace(tmp, path)


def _git(*args: str) -> None:
    """Best effort: a missing subcommand or a clean tree is not an error."""
    subprocess.run(["git", *args], cwd=ROOT, capture_output=True, stdin=subprocess.DEVNULL)


def commit(path: str, message: str) -> None:
    """Persist the manifest to git as soon as an id is known. An id that lives
    only on an ephemeral runner is lost if the run dies before the workflow's
    commit step, and the next run would upload the same video again."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    try:
        subprocess.run(["git", "add", os.path.relpath(path, ROOT)], cwd=ROOT, check=True,
                       stdin=subprocess.DEVNULL)
        # [skip ci]: this commit is bookkeeping, and publish-batch itself triggers on
        # content/*_publish.json. Without it every recorded id starts another run, which
        # queues behind -- and on 2026-12-14 killed -- the upload still in flight.
        subprocess.run(["git", "-c", "user.name=openhands",
                        "-c", "user.email=openhands@all-hands.dev",
                        "commit", "-q", "-m", f"{message} [skip ci]"], cwd=ROOT, check=True,
                       stdin=subprocess.DEVNULL)
        # Land the commit on top of whatever arrived while we ran. Two runs can
        # land a commit each in the same second; a bare push then loses the
        # loser's id, and the id is the only thing stopping a re-upload.
        # Measured 2026-11-03: a rejected push lost tSgNrHJGVoo and left a
        # duplicate 120-minute video live.
        #
        # A rebase is the wrong tool when someone else edited the same manifest:
        # 2026-12-14 the hold commit hit a conflict, the rebase stopped half-way,
        # every later pull refused with "unmerged files", and the hold was lost --
        # which is the very thing this function exists to prevent. A merge that
        # prefers our side for the manifest keeps the state we just wrote (the file
        # is a full rewrite of what we read plus our decision) and still takes any
        # other file origin changed.
        _git("rebase", "--abort")
        _git("merge", "--abort")
        subprocess.run(["git", "-c", "user.name=openhands",
                        "-c", "user.email=openhands@all-hands.dev",
                        "fetch", "origin", "main"],
                       cwd=ROOT, check=True, capture_output=True, timeout=120,
                       stdin=subprocess.DEVNULL)
        subprocess.run(["git", "-c", "user.name=openhands",
                        "-c", "user.email=openhands@all-hands.dev",
                        "merge", "-X", "ours", "--no-edit", "origin/main"],
                       cwd=ROOT, check=True, capture_output=True, timeout=120,
                       stdin=subprocess.DEVNULL)
        subprocess.run(["git", "push"], cwd=ROOT, check=True,
                       capture_output=True, timeout=300, stdin=subprocess.DEVNULL)
        print("  manifest committed")
    except subprocess.CalledProcessError as exc:
        print(f"  manifest commit failed (the workflow step will retry): {exc}",
              file=sys.stderr)


def _upload_capped(channel_id: str) -> str | None:
    """Return the recorded reset time if this channel is known to be upload-capped.

    ch4 is on a per-channel upload cap most days ("uploadLimitExceeded"); the pod
    records when it was hit and when it clears in content/upload_limit.json.
    Checking it here saves a 132 MB download on every capped tick.
    """
    from datetime import datetime, timezone
    path = os.path.join(ROOT, "content", "upload_limit.json")
    if not os.path.exists(path):
        return None
    rec = json.load(open(path, encoding="utf-8")).get("channels", {}).get(channel_id)
    if not rec or not rec.get("reset_at"):
        return None
    try:
        when = datetime.fromisoformat(rec["reset_at"].replace("Z", "+00:00"))
    except ValueError:
        return None
    return rec["reset_at"] if when > datetime.now(timezone.utc) else None


def _note_upload_capped(channel_id: str, detail: str) -> None:
    """Record a per-channel upload cap, with the reset the API actually honours.

    "uploadLimitExceeded" is the per-channel daily cap; it clears at midnight
    Pacific (08:00 UTC), not a few hours after it is hit. The pod's 3-hour probe
    window is wrong for this error, so set the reset to the next 08:00 UTC.
    """
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    reset = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if reset <= now:
        reset += timedelta(days=1)
    path = os.path.join(ROOT, "content", "upload_limit.json")
    data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"channels": {}}
    data.setdefault("channels", {})[channel_id] = {
        "hit_at": now.isoformat(timespec="seconds"),
        "reset_at": reset.isoformat(timespec="seconds"),
        "probe_hours": 24,
        "detail": detail[:200],
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"  recorded upload cap; resets {reset.isoformat(timespec='seconds')}")


def existing_titles(yt, channel_id: str) -> dict:
    """Map exact title -> video_id for everything already on the channel.

    This is the guard that makes a re-upload impossible even when the manifest
    is stale. `actions/checkout` pins the run to the SHA it was created with, so
    a run that starts after a sibling's commit still reads the manifest from
    *before* that commit -- that is exactly how night_120 was posted twice on
    2026-11-03 (F4qFHoVpEyI by one run, tSgNrHJGVoo by the next). The live
    channel is the only source that cannot be stale, so ask it.
    """
    up = yt.channels().list(part="contentDetails", id=channel_id).execute()
    pl = up["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    out, page = {}, None
    while True:
        req = yt.playlistItems().list(part="snippet", playlistId=pl, maxResults=50)
        if page:
            req = yt.playlistItems().list(part="snippet", playlistId=pl,
                                          maxResults=50, pageToken=page)
        r = req.execute()
        for it in r["items"]:
            sn = it["snippet"]
            out.setdefault(sn["title"], sn["resourceId"]["videoId"])
        page = r.get("nextPageToken")
        if not page:
            return out


def main() -> int:
    kill_switch.require_running("publish_batch")
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=MANIFEST)
    ap.add_argument("--only", action="append")
    ap.add_argument("--privacy", choices=["private", "unlisted", "public"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--forget", metavar="KEY",
                    help="clear a recorded video_id (for a known duplicate that was deleted)")
    ap.add_argument("--cache", default=os.path.join(ROOT, "work", "publish_cache"))
    ap.add_argument("--max-per-day", type=int, default=1,
                    help="long-form uploads allowed per channel per Bangkok day (0 = off)")
    ap.add_argument("--owner", choices=["agent", "af"], default="agent",
                    help="who is publishing: 'af' bypasses content/PAUSED, which is the "
                         "AGENT's refusal switch, but only for a channel content/OWNERS.json "
                         "gives to AF")
    ap.add_argument("--publish-at", metavar="ISO8601|slot", default=None,
                    help="schedule release (e.g. 2026-11-09T12:30:00Z): uploads "
                         "private with status.publishAt, so the slot fires even if "
                         "the cron that would flip it to public is dropped")
    args = ap.parse_args()

    with open(args.manifest, encoding="utf-8") as fh:
        man = json.load(fh)
    slug = man["channel_slug"]
    paused_path = os.path.join(ROOT, "content", "PAUSED")
    try:
        with open(paused_path, encoding="utf-8") as fh:
            paused = {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}
    except OSError:
        paused = set()
    if args.owner == "af":
        # PAUSED means "the agent may not produce here", not "nobody may" (K, 2026-12-01).
        # The bypass is narrow on purpose: it needs the channel named in OWNERS.json as AF's.
        owners_path = os.path.join(ROOT, "content", "OWNERS.json")
        with open(owners_path, encoding="utf-8") as fh:
            af_owned = set(json.load(fh).get("af") or {})
        if slug not in af_owned:
            print(f"{slug} is not AF-owned (content/OWNERS.json); refusing --owner af")
            return 2
    elif slug in paused:
        print(f"{slug} is paused (content/PAUSED); nothing to publish")
        return 0
    vids = man["videos"]
    retired = retire_exhausted(man)
    if retired:
        print(f"retired {len(retired)} held entr{'y' if len(retired) == 1 else 'ies'} "
              f"after {HELD_MAX_ATTEMPTS} attempts: {', '.join(retired)} -- a fresh "
              f"render is the only way forward", file=sys.stderr)
        if not args.dry_run:
            save(man, args.manifest)
            commit(args.manifest, f"publish({slug}): retire {', '.join(retired)}")
    if args.only:
        vids = [v for v in vids if v["key"] in args.only]

    if args.forget:
        hit = [v for v in man["videos"] if v["key"] == args.forget]
        if not hit or not hit[0].get("video_id"):
            sys.exit(f"{args.forget}: no recorded video_id to forget")
        print(f"{args.forget}: forgetting {hit[0]['video_id']}")
        for field in ("video_id", "url"):
            hit[0].pop(field, None)
        hit[0]["state"] = "ready"
        save(man, args.manifest)
        return 0

    # A terminal state means someone already decided this entry is not publishable as
    # it stands. Retrying it every run is what turned one missing file into a rail that
    # failed every three hours (2026-12-03: an entry marked "abandoned" still carried a
    # release URL for a 120-minute build that had been cancelled at the job wall, so
    # every run downloaded a 404 and died).
    todo = upload_order(vids)
    needs_rebuild = [v for v in vids if not v.get("video_id")
                     and v.get("state") in ("abandoned", "missing_source")]
    held = [v for v in vids if not v.get("video_id") and not _due(v)
            and v.get("state") != "blocked"]
    blocked = [v for v in vids if not v.get("video_id") and v.get("state") == "blocked"]
    done = [v for v in vids if v.get("video_id")]
    print(f"channel {slug} ({man['channel_id']}): {len(todo)} to publish, "
          f"{len(held)} held, {len(blocked)} blocked, {len(done)} already live")
    for v in blocked:
        # A block can come from the QA gate or from a hold that used every retry;
        # saying "QA veto" for the second one sends the reader to the wrong record
        # (2026-12-14: night_auto_202650_r174 was reported as a QA veto while its own
        # QA record said blocked:false).
        why = (v.get("blocked_reason")
               or "; ".join((v.get("qa") or {}).get("reasons") or [])
               or "no reason recorded")
        print(f"  {v['key']}: BLOCKED — {why}")
    for v in needs_rebuild:
        print(f"  {v['key']}: {v['state'].upper()} — needs a rebuild, not a retry")
    for v in held:
        print(f"  {v['key']}: held until {v.get('not_before')} — cadence, not a block")
    for v in done:
        print(f"  {v['key']}: already live {v['video_id']} — skipping")

    if args.dry_run:
        for v in todo:
            print(f"  {v['key']}: would upload {v['video_url']}")
            print(f"      title   {v['title']}")
            print(f"      privacy {args.privacy or v.get('privacy','public')}")
            print(f"      thumb   {v.get('thumbnail','-')}")
        return 0
    if not todo:
        # Still worth running when nothing new is due: a previously-live video
        # may be waiting on its playlist insert (see the repair pass).
        needs_repair = any(v.get("video_id") and v.get("playlist")
                           and not v.get("playlist_added") for v in man["videos"])
        if not needs_repair:
            print("nothing to do")
            return 0
        print("nothing new to upload; checking playlist repair")

    # Measured 2026-12-22: four dharma long-forms went live in one morning and every
    # one sat at 0-2 views while the same channel's Shorts reached 79-938. K's floor is
    # one a day; a second upload in the same Bangkok day waits for tomorrow's tick.
    if args.max_per_day:
        try:
            import longform_cadence
            already = longform_cadence.published_today(man["channel_id"])
            # The playlist lags a fresh upload; our own manifest does not (2026-12-24:
            # two went live in one run because the second check still saw zero).
            already = max(already, longform_cadence.count_today_local(man.get("videos")))
        except Exception as exc:  # noqa: BLE001 - quota or network, both are BLIND
            print(f"cadence check is BLIND ({exc}); deferring instead of guessing")
            return EXIT_WAITING
        if over_daily_cap(already, args.max_per_day):
            print(f"channel {man['channel_id']} already published {already} long-form "
                  f"today (max {args.max_per_day}); deferring to tomorrow's tick")
            return EXIT_WAITING

    capped = _upload_capped(man["channel_id"])
    if capped and todo:
        print(f"channel {man['channel_id']} is upload-capped until {capped}; "
              f"deferring (the scheduled tick will retry after the reset)")
        return EXIT_WAITING

    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    from google.oauth2.credentials import Credentials

    # Build credentials straight from the environment. yt_auth.load_credentials()
    # verifies the token's channel with channels.list, a quota-limited call: when
    # the shared daily quota is spent it cannot tell which channel a token owns
    # and gives up. Publishing must not depend on a read call, so the token is
    # taken as-is here and the channel is checked below, tolerating a quota 403.
    token = access_token(slug)
    creds = Credentials(token=token, refresh_token=os.environ[
        TOKEN_ENV.get(slug, f"YT_{slug.upper().replace('-', '_')}_REFRESH_TOKEN")],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

    # Refuse to post to the wrong channel before a single byte moves -- but a
    # quota error is not a wrong channel, so only a real mismatch aborts.
    try:
        res = yt.channels().list(part="snippet", mine=True).execute()
        got = res["items"][0]["id"] if res.get("items") else None
        if got != man["channel_id"]:
            sys.exit(f"WRONG CHANNEL: token is {got}, manifest says {man['channel_id']}")
        print(f"  authorised as {res['items'][0]['snippet']['title']} ({got})")
    except HttpError as exc:
        print(f"  channel check skipped ({exc.status_code}); "
              f"the per-channel secret pins the target channel", file=sys.stderr)

    os.makedirs(args.cache, exist_ok=True)
    # The live channel, not the manifest, is the authority on what is already
    # posted -- see existing_titles() for why the manifest can be stale.
    try:
        posted = existing_titles(yt, man["channel_id"])
        print(f"  channel holds {len(posted)} videos; will refuse to re-upload any of them")
    except HttpError as exc:
        print(f"  could not read the channel ({exc.status_code}); "
              f"falling back to the manifest's own video_id guard", file=sys.stderr)
        posted = {}
    rc = 0
    # A video_id is only proof if the live video is the one the entry describes.
    # One read call for the whole manifest; a mismatch is loud and makes the run
    # red, because it means a finished file was never uploaded (2026-12-02:
    # night_dharma_01 pointed at a 30-minute upload from 2026-11-08 while its own
    # duration said 98.9 minutes).
    ids = [v["video_id"] for v in man["videos"] if v.get("video_id")]
    try:
        live_secs = {}
        for i in range(0, len(ids), 50):
            res = yt.videos().list(part="contentDetails",
                                   id=",".join(ids[i:i + 50])).execute()
            for it in res.get("items", []):
                live_secs[it["id"]] = yt_duration.seconds(it["contentDetails"]["duration"])
        for key, vid in dead_ids(man, live_secs):
            print(f"  DEAD ID: {key} records {vid} as published, but the channel does not "
                  f"hold that video -- the entry is not live", file=sys.stderr)
            rc = 1
        for key, vid, want, got in duration_mismatches(man, live_secs):
            print(f"  STALE ID: {key} records {want/60:.1f} min but {vid} is only "
                  f"{got/60:.1f} min -- the recorded file is not the one that was uploaded",
                  file=sys.stderr)
            rc = 1
    except HttpError as exc:
        print(f"  duration check skipped ({exc.status_code})", file=sys.stderr)

    for v in todo:
        key = v["key"]
        if v["title"] in posted:
            vid = posted[v["title"]]
            print(f"\n{key}: SKIP — an identical title is already live ({vid}); "
                  f"recording it instead of re-uploading")
            v["video_id"] = vid
            v["url"] = f"https://youtu.be/{vid}"
            v["state"] = "published"
            save(man, args.manifest)
            commit(args.manifest, f"publish({slug}): {key} already live as {vid} — not re-uploaded")
            continue
        local = os.path.join(args.cache, f"{key}.mp4")
        if not (os.path.exists(local) and os.path.getsize(local) > 0):
            print(f"downloading {v['video_url']} -> {local}")
            req = urllib.request.Request(v["video_url"],
                                         headers={"User-Agent": "content-lab-publish/1.0"})
            try:
                with urllib.request.urlopen(req, timeout=1800) as src, open(local, "wb") as out:
                    while True:
                        chunk = src.read(1 << 18)
                        if not chunk:
                            break
                        out.write(chunk)
            except urllib.error.HTTPError as exc:
                # A dead artifact URL must not kill the whole batch: the other entries
                # are still publishable, and an entry whose source is gone needs a
                # rebuild, not a retry. 2026-12-03: a 404 here failed the entire dharma
                # job while genx published fine, and nothing surfaced the missing file.
                if os.path.exists(local) and os.path.getsize(local) == 0:
                    os.unlink(local)
                v["state"] = "missing_source"
                v["missing_since"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                save(man, args.manifest)
                print(f"  SOURCE GONE: {key} — {v['video_url']} answered {exc.code}; "
                      f"marked missing_source, needs a rebuild", file=sys.stderr)
                rc = 1
                continue
        privacy = args.privacy or v.get("privacy", "public")
        body = {
            "snippet": {
                "title": v["title"][:100],
                "description": clean_description(v.get("description", "")),
                "tags": v.get("tags", [])[:500],
                "categoryId": str(v.get("category_id", "22")),
                "defaultLanguage": "th",
                "defaultAudioLanguage": "th",
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
                "license": "youtube",
                "embeddable": True,
                # K, 2026-12-20: the whole channel is disclosed as altered/synthetic.
                "containsSyntheticMedia": True,
            },
        }
        # A scheduled release is the safe way to hit a fixed slot: YouTube holds
        # the video private and flips it public at publishAt on its own clock, so
        # a dropped cron tick cannot miss the slot. It requires privacyStatus
        # private; the API rejects publishAt on a public insert.
        slot = next_slot(man) if args.publish_at == "slot" else args.publish_at
        if slot:
            body["status"]["privacyStatus"] = "private"
            body["status"]["publishAt"] = slot
            v["publish_at"] = slot
            privacy = "private"
            print(f"  scheduled release at {slot} (held private until then)")
        # K, 2026-12-03: no clip is uploaded until something watched and listened to it. This is
        # the rail that actually publishes PCSEV long-form (measured 2026-12-05: a 20-minute file
        # went live through here while the gate only existed on the shorts and single-video paths).
        if upload_gate.precheck(local, title=v['title']):
            r = subprocess.run([sys.executable, os.path.join(HERE, "watch_listen.py"),
                                "--video", local, "--expect", (v["title"] + " " + v.get("description", ""))[:400],
                                "--record"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            print("  watch and listen: " + " ".join((r.stdout or r.stderr or "").split())[-300:])
            left = upload_gate.precheck(local, title=v['title'])
            if left:
                first = hold_entry(v, left)
                save(man, args.manifest)
                # Without this commit the hold lives only in the runner's checkout,
                # so the next run reads "ready" again and downloads the refused file
                # every 20 minutes (measured 2026-12-14: g123 retried 4x, g125 3x).
                commit(args.manifest, f"publish({slug}): hold {key}")
                print(f"  HELD {key}: " + "; ".join(left), file=sys.stderr)
                if first and not rc:
                    # A review refusal is a verdict on the file, not a broken upload. Exit 4 so
                    # the rail can report it without going red: a permanent red is how a real
                    # quota block hides (the lesson that produced classify()).
                    rc = 4
                continue
        print(f"\nuploading {key} ({os.path.getsize(local)/1e6:.0f} MB) as {privacy} ...")
        try:
            request = yt.videos().insert(
                part="snippet,status", body=body,
                media_body=MediaFileUpload(local, chunksize=16 * 1024 * 1024,
                                           resumable=True))
            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    print(f"  {int(status.progress() * 100)}%", flush=True)
        except HttpError as exc:
            text = str(exc)
            if "uploadLimitExceeded" in text or "Video Uploads per day" in text:
                _note_upload_capped(man["channel_id"], text)
                print(f"  {key}: channel upload cap hit; deferred to the next reset",
                      file=sys.stderr)
                continue
            print(f"  UPLOAD FAILED: {exc}", file=sys.stderr)
            rc = 1
            continue

        vid = response["id"]
        url = f"https://youtu.be/{vid}"
        v["video_id"] = vid
        # A live video with no timestamp cannot prove when it went out, and the cadence
        # check has nothing local to count: record it with the id.
        import longform_cadence
        v["published_at"] = longform_cadence.now_stamp()
        v["url"] = url
        v["state"] = "published"
        save(man, args.manifest)   # record BEFORE anything else can fail
        commit(args.manifest, f"publish({slug}): record {key}")
        print(f"  live: {url} ({response['status']['privacyStatus']}) — recorded")

        thumb = v.get("thumbnail")
        if thumb:
            path = thumb if os.path.isabs(thumb) else os.path.join(ROOT, thumb)
            try:
                yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(path)).execute()
                v["thumbnail_set"] = True
                save(man, args.manifest)
                print("  thumbnail set")
            except HttpError as exc:
                print(f"  thumbnail deferred ({exc.status_code}); "
                      f"set_thumbnails.py will finish it", file=sys.stderr)

        pl = v.get("playlist")
        if pl:
            try:
                yt.playlistItems().insert(part="snippet", body={"snippet": {
                    "playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
                v["playlist_added"] = True
                save(man, args.manifest)
                print(f"  added to playlist {pl}")
            except HttpError as exc:
                # Not fatal: the repair pass below retries every run until it
                # lands. A quota 403 here is the common case, and without the
                # retry the video would be live forever with the funnel still
                # pointing at an empty playlist.
                print(f"  playlist insert deferred ({exc.status_code}); "
                      f"the repair pass will retry", file=sys.stderr)

    # Repair pass: an entry can be live with its playlist insert missing -- a
    # quota 403 at upload time leaves it that way, and `state=published` means
    # the main loop never touches it again. Re-attempt every run; the flag makes
    # a success permanent, so this costs one call per not-yet-added video.
    pending = [v for v in man["videos"]
               if v.get("video_id") and v.get("playlist") and not v.get("playlist_added")]
    for v in pending:
        try:
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": v["playlist"],
                "resourceId": {"kind": "youtube#video", "videoId": v["video_id"]}}}).execute()
            v["playlist_added"] = True
            save(man, args.manifest)
            print(f"repaired: {v['key']} -> playlist {v['playlist']}")
        except HttpError as exc:
            print(f"  playlist repair deferred for {v['key']} ({exc.status_code})",
                  file=sys.stderr)

    # Thumbnail repair, for the same reason as the playlist one: a quota 403 at
    # upload time leaves a published video wearing a frame grabbed from its own
    # second minute, and nothing retries it. `thumbnails.set` is idempotent, so a
    # re-set costs nothing and the flag makes a success permanent.
    for v in [x for x in man["videos"]
              if x.get("video_id") and x.get("thumbnail") and not x.get("thumbnail_set")]:
        path = v["thumbnail"] if os.path.isabs(v["thumbnail"]) else os.path.join(ROOT, v["thumbnail"])
        if not os.path.exists(path):
            continue
        try:
            yt.thumbnails().set(videoId=v["video_id"],
                                media_body=MediaFileUpload(path)).execute()
            v["thumbnail_set"] = True
            save(man, args.manifest)
            print(f"repaired: {v['key']} -> thumbnail")
        except HttpError as exc:
            print(f"  thumbnail repair deferred for {v['key']} ({exc.status_code})",
                  file=sys.stderr)

    live = [v for v in man["videos"] if v.get("video_id")]
    # An id restored from a manifest written elsewhere has no `url` key; a KeyError here
    # turned a finished batch red after the uploads were already recorded (2026-12-14).
    print(f"\n{len(live)}/{len(man['videos'])} live: " +
          ", ".join(f"{v['key']}={v.get('url') or 'https://youtu.be/' + v['video_id']}" for v in live))
    return rc


if __name__ == "__main__":
    sys.exit(main())
