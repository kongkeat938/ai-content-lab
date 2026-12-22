#!/usr/bin/env python3
"""The mural series playlist: one owner for "which playlist does a story belong in".

Measured 2026-12-22: all eight live ramakien episodes carried
`playlist: PLU4aztRNvt28`, the retired science playlist, because
`add_release_to_manifest.CHANNELS["kongkeat"]` still held the science defaults.
No episode sat in a series playlist, so autoplay chained a mural story into an
explainer instead of the next episode, and no description linked a playlist at
all -- the watch-hours funnel the lane steers by did not exist.

The ledger `content/playlists.json` is the single record of the id, so the
publisher, the description builder and this tool cannot disagree about it.

    python3 scripts/af_playlist.py plan          # no network; exit 1 while work remains
    python3 scripts/af_playlist.py ensure --dry-run
    python3 scripts/af_playlist.py ensure        # needs YT_CH4_REFRESH_TOKEN + client id/secret
    python3 scripts/af_playlist.py ensure --prune PLU4aztRNvt28

Exit: 0 = every live episode is in the series playlist, 1 = work remains or the
run could not do its job (a spent quota is a failure, never a pass).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LEDGER = os.path.join(ROOT, "content", "playlists.json")
MANIFEST = os.path.join(ROOT, "content", "ch4_publish.json")

SERIES_KEY = "kongkeat"
SERIES = "mural"
# The channel slug is not the secret's name: ch4's token is the one the upload
# rail uses, and a KeyError here is what a wrong guess looks like (2026-12-22).
TOKEN_ENV = {"kongkeat": "YT_CH4_REFRESH_TOKEN"}
PLAYLIST_TITLE = "จิตรกรรมเล่าความ: รามเกียรติ์จากผนังวัดพระศรีรัตนศาสดาราม"
PLAYLIST_DESC = (
    "เรื่องเล่ารามเกียรติ์จากจิตรกรรมฝาผนัง ณ พระระเบียงวัดพระศรีรัตนศาสดาราม "
    "เรียงตามลำดับเรื่องในตัวบท ทุกภาพคือภาพเขียนจริงบนผนังพร้อมเครดิตผู้สร้างและสัญญา"
    "อนุญาต (CC0 / CC BY) ในแต่ละตอน เปิดต่อเนื่องเพื่อฟังเรื่องราวจนจบ."
)
LIVE_STATES = {"published", "ready"}


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: str, doc) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def series_id(ledger: dict) -> str:
    return ((ledger.get("channels") or {}).get(SERIES_KEY) or {}).get(SERIES, {}).get("id", "")


def record_series(ledger: dict, playlist_id: str, when: str | None = None) -> dict:
    channels = ledger.setdefault("channels", {})
    slot = channels.setdefault(SERIES_KEY, {}).setdefault(SERIES, {})
    slot.update({"id": playlist_id, "title": PLAYLIST_TITLE,
                 "recorded_at": when or dt.datetime.now(dt.timezone.utc)
                 .replace(microsecond=0).isoformat()})
    return ledger


def is_mural(entry: dict) -> bool:
    return (entry.get("content") or "").startswith("content/af_longform/") \
        and entry.get("state") in LIVE_STATES and bool(entry.get("video_id"))


def plan(manifest: dict, ledger: dict) -> dict:
    """What still has to happen for every live mural episode to sit in the series playlist."""
    pid = series_id(ledger)
    out = {"playlist_id": pid, "retarget": [], "missing": [], "ok": []}
    for entry in manifest.get("videos", []):
        if not is_mural(entry):
            continue
        key = entry.get("key") or entry.get("video_id")
        if not pid or entry.get("playlist") != pid:
            out["retarget"].append(key)
        elif not entry.get("playlist_added"):
            out["missing"].append(key)
        else:
            out["ok"].append(key)
    return out


FOLLOW_LINE = "ฝากกดติดตามช่อง PCSEV"


def with_funnel(description: str, playlist_id: str) -> str:
    """The description with one line pointing at the series playlist.

    Idempotent: a description that already links the list is returned untouched, so
    a re-run cannot stack the line. It goes just above the follow prompt, where a
    viewer is already being asked to do something, rather than after the credits.
    """
    if not playlist_id or f"playlist?list={playlist_id}" in description:
        return description
    line = f"ฟังต่อเป็นชุด เรียงตามลำดับเรื่อง: https://www.youtube.com/playlist?list={playlist_id}"
    lines = description.split("\n")
    at = next((i for i, ln in enumerate(lines) if FOLLOW_LINE in ln), None)
    if at is None:
        return description.rstrip("\n") + "\n\n" + line + "\n"
    return "\n".join(lines[:at] + [line, ""] + lines[at:])


def retarget(manifest: dict, playlist_id: str) -> list[str]:
    """Point every live mural entry at the series playlist and ask for the insert again."""
    changed = []
    for entry in manifest.get("videos", []):
        if not is_mural(entry):
            continue
        if entry.get("playlist") != playlist_id:
            entry["playlist"] = playlist_id
            entry["playlist_added"] = False
            changed.append(entry.get("key") or entry.get("video_id"))
    return changed


def service(slug: str = SERIES_KEY):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    env = TOKEN_ENV.get(slug, f"YT_{slug.upper()}_REFRESH_TOKEN")
    if env not in os.environ:
        raise SystemExit(f"BLOCKED: {env} is not set; the rail cannot reach the channel")
    creds = Credentials(
        token=None, refresh_token=os.environ[env],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"])
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def create_playlist(yt) -> str:
    body = {"snippet": {"title": PLAYLIST_TITLE, "description": PLAYLIST_DESC},
            "status": {"privacyStatus": "public"}}
    res = yt.playlists().insert(part="snippet,status", body=body).execute()
    return res["id"]


def add_video(yt, playlist_id: str, video_id: str) -> None:
    """Insert one episode. A 409 means it is already there -- the goal, not a fault."""
    from googleapiclient.errors import HttpError

    try:
        yt.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": playlist_id,
            "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()
    except HttpError as exc:
        if exc.status_code != 409:
            raise


def playlist_items(yt, playlist_id: str) -> list[tuple[str, str]]:
    """(playlistItem id, video id) for every item, so an item can be removed by id."""
    out: list[tuple[str, str]] = []
    page = ""
    while True:
        res = yt.playlistItems().list(part="contentDetails", playlistId=playlist_id,
                                      maxResults=50, pageToken=page).execute()
        for item in res.get("items", []):
            out.append((item["id"], item["contentDetails"]["videoId"]))
        page = res.get("nextPageToken", "")
        if not page:
            return out


def live_snippet(yt, video_id: str) -> dict:
    res = yt.videos().list(part="snippet", id=video_id).execute()
    items = res.get("items") or []
    if not items:
        raise SystemExit(f"BLOCKED: video {video_id} is not readable with this token")
    return items[0]["snippet"]


def link_descriptions(yt, manifest: dict, playlist_id: str, apply: bool) -> list[str]:
    """Put the funnel line on every live episode that lacks it.

    videos.update(part="snippet") replaces the whole snippet, so the live title, tags
    and category are read back and sent unchanged -- only the description differs.
    """
    changed, failed = [], []
    for entry in manifest.get("videos", []):
        if not is_mural(entry):
            continue
        try:
            live = live_snippet(yt, entry["video_id"])
            new = with_funnel(live.get("description", ""), playlist_id)
            if new == live.get("description", ""):
                continue
            if apply:
                body = {"id": entry["video_id"], "snippet": {
                    "title": live.get("title", ""), "description": new,
                    "tags": live.get("tags", []),
                    "categoryId": live.get("categoryId", "22")}}
                yt.videos().update(part="snippet", body=body).execute()
            changed.append(entry.get("key"))
            print(f"  {'linked' if apply else 'would link'} {entry.get('key')}")
        except SystemExit:
            raise
        except Exception as exc:
            failed.append(f"{entry.get('key')}: {exc}")
            print(f"  FAILED {entry.get('key')}: {exc}", file=sys.stderr)
    return changed + failed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("plan", "ensure", "link"))
    ap.add_argument("--manifest", default=MANIFEST)
    ap.add_argument("--ledger", default=LEDGER)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--prune", default="",
                    help="playlist id to remove the mural episodes from (the old science list)")
    args = ap.parse_args()

    manifest = load_json(args.manifest, {"videos": []})
    ledger = load_json(args.ledger, {"channels": {}})
    state = plan(manifest, ledger)

    if args.action == "plan":
        print(f"series playlist: {state['playlist_id'] or '(not recorded yet)'}")
        print(f"  already in it: {len(state['ok'])}")
        print(f"  pointing elsewhere: {len(state['retarget'])} {state['retarget'][:4]}")
        print(f"  in it but never inserted: {len(state['missing'])} {state['missing'][:4]}")
        return 0 if state["playlist_id"] and not state["retarget"] and not state["missing"] else 1

    if args.action == "link":
        if not state["playlist_id"]:
            raise SystemExit("BLOCKED: no series playlist recorded; run `ensure` first")
        yt = service()
        done = link_descriptions(yt, manifest, state["playlist_id"], apply=not args.dry_run)
        print(f"{len(done)} episode(s) "
              f"{'linked' if not args.dry_run else 'need linking'}")
        return 0

    if args.dry_run:
        print(f"would create: {not state['playlist_id']} · retarget {len(state['retarget'])} · "
              f"insert {len(state['missing']) + len(state['retarget'])}"
              + (f" · prune {args.prune}" if args.prune else ""))
        return 0

    yt = service()
    pid = state["playlist_id"]
    if not pid:
        pid = create_playlist(yt)
        record_series(ledger, pid)
        save_json(args.ledger, ledger)
        print(f"created series playlist {pid}")

    changed = retarget(manifest, pid)
    if changed:
        save_json(args.manifest, manifest)
        print(f"retargeted {len(changed)} episode(s) at {pid}: {changed[:4]}")

    failures = []
    for entry in manifest.get("videos", []):
        if not is_mural(entry) or entry.get("playlist") != pid or entry.get("playlist_added"):
            continue
        try:
            add_video(yt, pid, entry["video_id"])
            entry["playlist_added"] = True
            save_json(args.manifest, manifest)
            print(f"  added {entry.get('key')} -> {pid}")
        except Exception as exc:  # a spent quota must fail the run, not look done
            failures.append(f"{entry.get('key')}: {exc}")
            print(f"  FAILED {entry.get('key')}: {exc}", file=sys.stderr)

    if args.prune:
        # The murals sat in the retired science playlist; leaving them there puts a
        # story episode in front of an explainer audience. Removing an item costs 50
        # units, so this only runs when the flag names the list.
        keep = {e["video_id"] for e in manifest.get("videos", []) if is_mural(e)}
        try:
            for item_id, video_id in playlist_items(yt, args.prune):
                if video_id in keep:
                    yt.playlistItems().delete(id=item_id).execute()
                    print(f"  removed {video_id} from {args.prune}")
        except Exception as exc:
            failures.append(f"prune {args.prune}: {exc}")

    left = plan(manifest, ledger)
    if failures or left["retarget"] or left["missing"]:
        print(f"INCOMPLETE: {len(left['retarget'])} retarget · {len(left['missing'])} missing · "
              f"{len(failures)} error(s)", file=sys.stderr)
        return 1
    print(f"OK: {len(left['ok'])} live episode(s) in {pid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
