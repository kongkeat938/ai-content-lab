#!/usr/bin/env python3
"""Backfill YouTube's "Altered or Synthetic" disclosure on existing uploads.

`videos.list` never returns `containsSyntheticMedia` (the API reference says it is
"echoed in write responses, not returned by videos.list"), so the only proof a clip
is labelled is the write echo from `videos.update` -- which this tool records in
`content/ai_labels.json`. Measured 2026-12-19: 726 uploads across four channels, none
carrying the flag, because no publisher ever sent it.

`videos.update` costs 50 quota units, so the budget matters: uploads cost 1,600 each
and must keep working. `--limit` defaults to 40 (2,000 units) and the ledger stops a
second spend on the same id.

    python3 scripts/ai_label.py --report
    python3 scripts/ai_label.py --apply --limit 40
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import channel_scope  # noqa: E402  (scripts/ is on sys.path for every rail)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LEDGER = os.path.join(ROOT, "content", "ai_labels.json")
UPDATE_COST = 50
# What one upload costs (insert 1600 + the reads around it). The label pass must never
# eat this: on 2026-12-22 a 6,000-unit label run left dharma with no quota and the next
# Short went BLIND (403 on the duplicate check), which looks like a broken rail.
UPLOAD_COST = 1600
DAY_CAP = 10000
# Leave this much of the day for the channel's own publishing before labelling starts.
PUBLISH_RESERVE = 3400
# Everything the API accepts back in `status`; read-only keys (uploadStatus,
# madeForKids, failureReason, rejectionReason) are dropped or update fails.
WRITABLE = ("privacyStatus", "license", "embeddable", "publicStatsViewable",
            "selfDeclaredMadeForKids", "publishAt")


def credentials(refresh: str):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials(
        token=None, refresh_token=refresh,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"])
    creds.refresh(Request())
    return creds


def service(refresh: str):
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=credentials(refresh),
                 cache_discovery=False)


def status_body(video_id: str, status: dict) -> dict:
    """The whole writable status back, plus the disclosure flag."""
    keep = {k: status[k] for k in WRITABLE if k in status}
    keep["containsSyntheticMedia"] = True
    return {"id": video_id, "status": keep}


def uploads(yt) -> tuple[str, list]:
    """(channel_id, video ids) newest first."""
    ch = call(yt.channels().list(part="contentDetails", mine=True))["items"][0]
    playlist = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        res = call(yt.playlistItems().list(part="contentDetails", playlistId=playlist,
                                           maxResults=50, pageToken=token))
        ids += [i["contentDetails"]["videoId"] for i in res.get("items", [])]
        token = res.get("nextPageToken")
        if not token:
            # The uploads playlist can repeat an id across pages (measured 2026-12-21:
            # 793 rows, 790 ids); a duplicate would spend 50 units twice.
            return ch["id"], list(dict.fromkeys(ids))


def load_ledger(path: str = LEDGER) -> dict:
    if not os.path.exists(path):
        return {"labelled": {}}
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc.setdefault("labelled", {})
    return doc


def save_ledger(doc: dict, path: str = LEDGER) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, path)


def parts_for(with_language: bool, want_lang: bool) -> str:
    """The update's `part` list -- one call pays 50 units whether it carries one or two."""
    return "status,snippet" if (with_language and want_lang) else "status"


def pending(ids: list, ledger: dict) -> list:
    done = ledger.get("labelled", {})
    return [i for i in ids if i not in done]


def interleave(lists: list) -> list:
    """One clip from each channel in turn, so no channel waits behind another."""
    out, i = [], 0
    while True:
        row = [lst[i] for lst in lists if i < len(lst)]
        if not row:
            return out
        out += row
        i += 1


def call(request, tries: int = 10, delay: float = 3.0):
    """Run one API request, retrying the 403 that YouTube returns near the ceiling.

    Measured 2026-12-21: with the project at its daily limit the same cheap call succeeded
    6 times in 10, so a single 403 proves nothing -- the answer is a retry, not a surrender.
    """
    from googleapiclient.errors import HttpError

    for attempt in range(tries):
        try:
            return request.execute(num_retries=0)
        except HttpError as err:
            if not is_quota_error(err) or attempt == tries - 1:
                raise
            time.sleep(delay * (attempt + 1))
    raise RuntimeError("unreachable")


def is_quota_error(err: Exception) -> bool:
    text = str(err)
    return "quotaExceeded" in text or "quota" in text.lower() and "403" in text


TOKEN_SLUG = {"YT_CH1_REFRESH_TOKEN": "genx", "YT_CH2_REFRESH_TOKEN": "dharma",
              "YT_CH3_REFRESH_TOKEN": "genx", "YT_CH4_REFRESH_TOKEN": "kongkeat"}


def channels() -> list:
    """Only the channels ak runs (content/CHANNELS_ACTIVE.json).

    This enumerator used to return every token present in the environment, which is why a retired
    channel kept reappearing in every report: the token was still set, so watch_hours.py, ai-label and
    the rest walked it as if it were live. The scope file is the filter now -- K, 2027-01-02, "ทำช่อง
    dharma+genx 2 ช่องเท่านั้น ... ที่เหลือไม่ต้องมาอัปเดตให้เห็นอีก".
    """
    try:
        active = set(channel_scope.active())
    except Exception as e:
        print(f"NOTE: channel scope unreadable ({e}); every token counts as active", file=sys.stderr)
        active = None
    out = []
    for env in ("YT_CH1_REFRESH_TOKEN", "YT_CH2_REFRESH_TOKEN",
                "YT_CH3_REFRESH_TOKEN", "YT_CH4_REFRESH_TOKEN"):
        value = os.environ.get(env)
        if not value:
            continue
        slug = TOKEN_SLUG.get(env, env.split("_")[1].lower())
        if active is not None and slug not in active:
            continue
        out.append((env.split("_")[1].lower(), env, value))
    return out


def report() -> int:
    ledger = load_ledger()
    total = 0
    for slug, env, refresh in channels():
        try:
            ch_id, ids = uploads(service(refresh))
        except Exception as err:  # noqa: BLE001 - a dead token must not stop the rest
            print(f"{slug}: cannot read channel -- {str(err)[:110]}")
            continue
        left = pending(ids, ledger)
        total += len(ids)
        print(f"{slug} {ch_id}: {len(ids)} uploads, "
              f"{len(ids) - len(left)} labelled, {len(left)} to go")
    print(f"total uploads {total}; ledger {LEDGER} "
          f"({len(ledger['labelled'])} ids recorded)")
    return 0


def run_plan(order: list, owners: dict, ledger: dict, lang=None,
             lang_doc: dict | None = None, skip: set | None = None) -> dict:
    """Label one planned clip at a time; a channel whose quota is spent is dropped.

    Each channel is its own Google account with its own 10,000 units, so one
    exhausted channel must not stop the others. Measured 2026-12-23: a 403 on ch4
    (the busiest account) ended the whole run after 8 labels, while ch1/ch2/ch3
    still had quota -- the debt on dharma (219 clips) never moved.
    """
    spent = skipped = 0
    dead: set[str] = set(skip or ())
    for vid in order:
        slug, ch_id, yt = owners[vid]
        if slug in dead:
            continue
        try:
            cur = call(yt.videos().list(part="status,snippet" if lang else "status",
                                        id=vid))["items"][0]
            want_lang = bool(lang) and lang.needs_fix(cur["snippet"])
            labelled = cur["status"].get("containsSyntheticMedia") is True
            if labelled and not want_lang:
                # The field IS returned to the owner in some API versions; when it is,
                # a re-run costs one read instead of 50 units.
                ledger["labelled"][vid] = {"at": datetime.now(timezone.utc)
                                           .strftime("%Y-%m-%dT%H:%M:%SZ"),
                                           "channel": ch_id, "slug": slug,
                                           "via": "read"}
                save_ledger(ledger)
                skipped += 1
                continue
            body = status_body(vid, cur["status"])
            parts = parts_for(bool(lang), want_lang)
            if want_lang:
                body["snippet"] = lang.body(cur["snippet"])
            res = call(yt.videos().update(part=parts, body=body))
        except Exception as err:  # noqa: BLE001
            if is_quota_error(err):
                dead.add(slug)
                print(f"{slug}: quota is spent after {spent} updates; "
                      f"dropping this channel for the rest of the run")
                save_ledger(ledger)
                if all(owners[v][0] in dead for v in order):
                    print("every channel is out of quota; stopping cleanly")
                    break
                continue
            print(f"  {vid}: refused -- {str(err)[:110]}")
            continue
        ok = bool(res.get("status", {}).get("containsSyntheticMedia"))
        thai = (res.get("snippet") or {}).get("defaultAudioLanguage")
        print(f"  {vid} ({slug}): labelled={ok}"
              + (f" audio={thai}" if want_lang else ""))
        if want_lang and thai == lang.WANT:
            lang_doc["fixed"][vid] = {"at": datetime.now(timezone.utc).isoformat(),
                                      "channel": slug,
                                      "from": cur["snippet"].get("defaultAudioLanguage")}
            lang.save_ledger(lang_doc)
        if ok:
            ledger["labelled"][vid] = {
                "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "channel": ch_id, "slug": slug}
            spent += 1
            save_ledger(ledger)
        time.sleep(0.2)
    save_ledger(ledger)
    return {"spent": spent, "skipped": skipped, "dead": sorted(dead)}


def manifest_for(ch_id: str) -> str | None:
    """The channel's Shorts manifest, found by channel id (the slugs differ)."""
    import publish_shorts
    for cfg in publish_shorts.CHANNELS.values():
        if cfg.get("channel_id") == ch_id:
            return cfg.get("manifest")
    return None


def spent_today(ch_id: str, manifest: str | None, ledger: dict,
                lang_doc: dict | None, today: str, slug: str | None = None) -> int:
    """An estimate of the channel's quota already used today, from our own records.

    The Data API does not report remaining quota, and a blind 403 is expensive: it
    ends a publish. Labels and language fixes are 50 units, an upload 1,600, and the
    reads around them are small -- so the ledgers give a usable floor.
    """
    used = 0
    for doc in (ledger.get("labelled", {}), (lang_doc or {}).get("fixed", {})):
        # The label ledger records the channel id, the language ledger the slug.
        used += sum(UPDATE_COST for row in doc.values()
                    if isinstance(row, dict)
                    and str(row.get("channel")) in (ch_id, slug)
                    and str(row.get("at", ""))[:10] == today)
    if manifest and os.path.exists(manifest):
        with open(manifest, encoding="utf-8") as fh:
            for row in (json.load(fh).get("shorts") or {}).values():
                if isinstance(row, dict) and str(row.get("posted_at", ""))[:10] == today:
                    used += UPLOAD_COST
    return used


def affordable(used_by_slug: dict, asked: int) -> int:
    """How many clips this run may label and still leave the publish reserve.

    The quota is per ACCOUNT, so the answer is one number for the whole run, not a
    verdict per channel: two channels that each looked affordable spent 6,000 units
    between them on 2026-12-27 and left the evening publish short.
    """
    budget = DAY_CAP - PUBLISH_RESERVE - sum(used_by_slug.values())
    return max(0, min(asked, budget // UPDATE_COST))


def apply(limit: int, with_language: bool = False) -> int:
    """Write the disclosure, and (with_language) declare the audio Thai in the same call.

    `videos.update` costs 50 units whether it carries one part or two, so a clip that
    needs both fixes must pay once, not twice: the language debt measured 2026-12-21
    (~429 posts) sits on the same videos as this one, and paying it in a separate pass
    would cost another day of the project's 10,000.
    """
    lang = None
    if with_language:
        import fix_language
        lang = fix_language
        lang_doc = lang.load_ledger()
    ledger = load_ledger()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    owners, queues, broke, used_by_slug = {}, [], set(), {}
    for slug, env, refresh in channels():
        try:
            yt = service(refresh)
            ch_id, ids = uploads(yt)
        except Exception as err:  # noqa: BLE001
            print(f"{slug}: cannot read channel -- {str(err)[:110]}")
            continue
        used_by_slug[slug] = spent_today(ch_id, manifest_for(ch_id), ledger,
                                          lang_doc if lang else None, today, slug)
        todo = pending(ids, ledger)
        if lang:
            # A clip the language pass already fixed still needs the label, and one
            # the label ledger already holds still needs the language: the union.
            fixed = lang_doc["fixed"]
            todo = [i for i in ids if i not in ledger["labelled"] or i not in fixed]
        queues.append(todo)
        for vid in todo:
            owners[vid] = (slug, ch_id, yt)
        print(f"{slug}: {len(todo)} pending ({used_by_slug[slug]} units booked today)")
    # The quota is per ACCOUNT, not per channel. Measured 2026-12-27: two manual
    # runs at 10:20 UTC each saw its own channel under the reserve and spent 6,000
    # units between them, so the evening publish went short -- the 12-24 incident
    # in a new shape. The reserve is now checked against the account total, and the
    # run's own limit is clamped to what the day can still afford.
    account_used = sum(used_by_slug.values())
    afford = affordable(used_by_slug, limit)
    if afford <= 0:
        print(f"{account_used} units already booked account-wide; keeping the rest "
              f"for publishing -- nothing labelled this run")
        return 0
    if afford < limit:
        print(f"{account_used} units booked account-wide; {afford} clips affordable "
              f"(asked {limit}) -- the rest of the day is kept for publishing")
        limit = afford
    order = interleave(queues)[:limit]
    print(f"labelling {len(order)} clips, one per channel in turn")
    stats = run_plan(order, owners, ledger, lang, lang_doc if lang else None,
                     skip=broke)
    spent, skipped = stats["spent"], stats["skipped"]
    save_ledger(ledger)
    left = len(order) - spent - skipped
    print(f"labelled {spent} clips this run ({spent * UPDATE_COST} quota units)"
          + (f", {skipped} already labelled (read, free)" if skipped else ""))
    if spent == 0 and skipped == 0 and order:
        # INC-004: a run that planned work and did none must be red, not quiet.
        print("FAILED: nothing was labelled -- the quota or the token is the cause",
              file=sys.stderr)
        return 1
    if left > 0:
        print(f"{left} planned clips were refused (quota); the next run resumes")
    return 0


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description="backfill the AI (A/S) disclosure")
    ap.add_argument("--report", action="store_true", help="count what is left")
    ap.add_argument("--apply", action="store_true", help="write the flag")
    ap.add_argument("--limit", type=int, default=40,
                    help=f"updates this run (default 40 = {40 * UPDATE_COST} units)")
    ap.add_argument("--with-language", action="store_true",
                    help="also declare the audio Thai in the same update (pays once)")
    args = ap.parse_args(argv)
    if args.apply:
        return apply(args.limit, with_language=args.with_language)
    return report()


if __name__ == "__main__":
    raise SystemExit(main())
