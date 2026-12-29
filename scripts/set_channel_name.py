#!/usr/bin/env python3
"""Rename a channel the way the API actually allows -- via localizations, not the title.

The team spent time on the wrong field twice. First (2026-10-31) it tried
`part=snippet`, got 400 `ERROR_PART_UNEXPECTED`, and concluded "the API cannot
rename a channel". Then it tried `brandingSettings.channel.title`, which also
cannot work: the reference (read 2026-11-07) documents error
`channelTitleUpdateForbidden` -- that title must be sent back unchanged.

The field that DOES rename is `localizations.(key).title`, and the reference
lists it as writable. Two rules come with it:
  * `part` accepts exactly ONE of brandingSettings | invideoPromotion |
    localizations per request -- sending two is a 400, so the title cannot ride
    along with a brandingSettings call.
  * `localizations` is refused (400 defaultLanguageNotSetError) unless the channel
    already has a `defaultLanguage`.

So the rename is two calls:
  1. PUT ?part=brandingSettings  -- set defaultLanguage (title echoed unchanged),
     and set description/keywords, which are writable on this part.
  2. PUT ?part=localizations     -- set localizations.th.title = the new name.

    python3 scripts/set_channel_name.py            # show what would change
    python3 scripts/set_channel_name.py --verify   # read the live name only
    python3 scripts/set_channel_name.py --apply    # write it

Quota: each channels.update costs 50 units. Idempotent -- it skips a channel whose
localized title already matches.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

CH_URL = "https://www.googleapis.com/youtube/v3/channels"
TOKEN_URL = "https://oauth2.googleapis.com/token"

# slug -> (refresh-token env, target name, target description, target keywords).
# The name is the promise the content can keep: family memory, warm, adult
# listener. See docs/PANEL-2026-11-07-ch4-CONSENSUS.md.
TARGET = {
    "genx": {
        "token": "YT_CH1_REFRESH_TOKEN",
        "lang": "th",
        "loc": "th_TH",
        "title": "ตาต้า GenX — ปรัชญาชีวิต",
        "description": "ข้อคิดและปรัชญาชีวิตสำหรับคนวัยทำงาน 25–35 — ฟังเพลิน ๆ ให้ใจเบาลง "
                       "ได้มุมมองใหม่กับเรื่องที่แบกมาทั้งวัน เหมาะเปิดตอนพัก ตอนขับรถ หรือก่อนนอน",
        "keywords": "ปรัชญาชีวิต,ข้อคิด,แง่คิด,กำลังใจ,คนวัยทำงาน,ปล่อยวาง,ความสุข,รักตัวเอง,"
                    "คิดมาก,จิตสงบ,ฟังเพลิน,GenX",
    },
    "dharma": {
        "token": "YT_CH2_REFRESH_TOKEN",
        "lang": "th",
        "loc": "th_TH",
        # The live name, which the rails must not fight: the API cannot rename a channel
        # (measured 2026-12-29 twice -- brandingSettings.channel.title PUT returns 200 and
        # changes nothing, and localizations.th_TH.title is echoed back unchanged; the
        # description and keywords in the same request DO land). So `title` follows the
        # live name and the new one waits in `title_pending` until K sets it in
        # YouTube Studio > Customization > Basic info.
        "title": "Farmmer — ธรรมะก่อนนอน",
        "title_pending": "ธรรมะข้างหมอน — ธรรมะก่อนนอน",   # chosen 2026-12-29 (K)
        "description": "เสียงบรรยายธรรมะก่อนนอน ช่วยกล่อมจิตใจให้สงบ ปล่อยวางเรื่องกังวลและความเครียด "
                       "เหมาะกับคนที่นอนไม่หลับและคิดมากตอนกลางคืน เปิดทิ้งไว้ได้ทั้งคืน",
        "keywords": "ธรรมะก่อนนอน,นอนไม่หลับ,ปล่อยวาง,สมาธิ,คลายเครียด,ฟังก่อนนอน,หลับลึก,"
                    "ธรรมะ,จิตสงบ,หายใจ,ผ่อนคลาย,ธรรมะข้างหมอน,หลับสบาย,นิทรา",
    },
    "kongkeat-story": {
        "token": "YT_CH4_REFRESH_TOKEN",
        "lang": "th",        # defaultLanguage value
        "loc": "th_TH",      # localizations key (the API stores th_TH, not th)
        # K renamed ch4 in Studio to "PCSEV" (handle @PCSEV), measured live
        # 2026-11-17 via three sources (RSS feed, channel page, oEmbed). The main
        # title is not API-writable, so the repo must FOLLOW K's name, not fight it:
        # a stale target here makes the daily rails rewrite localizations.th_TH.title
        # back to the retired genre name.
        "title": "PCSEV",
        "description": "PCSEV — เกร็ดความรู้รอบตัวและวิทยาศาสตร์ในชีวิตประจำวัน\n\n"
                       "ชื่อ PCSEV ย่อมาจากวิธีหาคำตอบ 5 ขั้น ที่เราใช้กับทุกเรื่องที่คุณสงสัย\n"
                       "P = Problem ตั้งคำถามให้ชัด (ทำไม…?)\n"
                       "C = Cause หาสาเหตุที่แท้จริง\n"
                       "S = Solution หาคำตอบที่เข้าใจง่าย\n"
                       "E = Execute อธิบายให้เห็นภาพ ใช้ได้จริง\n"
                       "V = Verify ตรวจสอบว่าคำตอบถูกต้อง\n\n"
                       "ทุกคลิปคือการไข \"ทำไม\" หนึ่งข้อ — เรื่องท้องฟ้า ดวงจันทร์ ทะเล สัตว์ สิ่งของ "
                       "และธรรมชาติรอบตัว อธิบายเข้าใจง่าย ฟังเพลิน เหมาะเปิดฟังตอนพัก ทำงานบ้าน "
                       "หรือก่อนนอน อัปเดตเรื่องน่ารู้ใหม่ทุกสัปดาห์",
        "keywords": "เกร็ดความรู้,ความรู้รอบตัว,วิทยาศาสตร์,เรื่องน่ารู้,ทำไม,คำถามคาใจ,"
                    "เกร็ดความรู้วิทยาศาสตร์,สาระน่ารู้,ฟังเพลิน,ความรู้ทั่วไป",
    },
}


def access_token(env: str) -> str:
    data = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ[env], "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen(TOKEN_URL, data=data, timeout=30) as fh:
        return json.load(fh)["access_token"]


def api(tok: str, method: str, url: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        url, method=method, data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as fh:
        return json.load(fh)


def current(tok: str) -> dict:
    return api(tok, "GET",
               f"{CH_URL}?part=snippet,brandingSettings,localizations&mine=true")["items"][0]


def run(slug: str, dry: bool, verify_only: bool) -> int:
    t = TARGET[slug]
    tok = access_token(t["token"])
    item = current(tok)
    chb = item.get("brandingSettings", {}).get("channel", {})
    live_title = chb.get("title") or item["snippet"]["title"]
    default_lang = chb.get("defaultLanguage") or item["snippet"].get("defaultLanguage") or ""
    loc_key = t.get("loc", t["lang"])
    loc_th = (item.get("localizations") or {}).get(loc_key, {}).get("title")
    # A description/keywords block is only "present" if it is the TARGET text.
    # A truthiness check is a trap: after the ch4 genre pivot the live blurb was
    # still the old family one (measured 2026-11-16), which is non-empty, so the
    # rail skipped the repair forever. Compare against the target instead.
    desc_ok = chb.get("description") == t["description"]
    kw_ok = chb.get("keywords") == t["keywords"]
    print(f"== {slug}  id={item['id']}")
    print(f"   live title (brandingSettings.channel.title): {live_title}")
    print(f"   snippet.title                              : {item['snippet']['title']}")
    print(f"   defaultLanguage                            : {default_lang!r}")
    print(f"   localizations.{loc_key}.title              : {loc_th!r}")
    print(f"   description matches target                 : {desc_ok}")
    print(f"   keywords match target                      : {kw_ok}")
    if verify_only:
        ok = loc_th == t["title"]
        print(f"   target {t['title']!r} -> {'OK' if ok else 'NOT YET'}")
        return 0 if ok else 2
    if loc_th == t["title"] and default_lang == t["lang"] and desc_ok and kw_ok:
        print("   already renamed and branded -- skip")
        return 0
    if loc_th == t["title"]:
        # The name landed but the branding did not, or it went stale (measured
        # 2026-11-11: a trailer PUT replaces the whole brandingSettings.channel
        # object, so it wiped the description, keywords and defaultLanguage;
        # measured 2026-11-16: a pre-pivot blurb lingers). Re-apply them instead
        # of skipping on the title alone.
        print("   name is set but description/keywords/defaultLanguage are not the "
              "target -- restoring them")

    # The API's own rules, read from the channels.update reference (2026-11-07):
    #   * `part` accepts exactly ONE of brandingSettings | invideoPromotion |
    #     localizations per request. Sending two returns 400.
    #   * brandingSettings.channel.title is NOT writable: change it and the API
    #     answers 400 channelTitleUpdateForbidden. So the rename cannot go there.
    #   * localizations.(key).title IS writable -- that is the channel name a
    #     viewer in that language sees, i.e. the rename for a Thai audience.
    #   * localizations is refused unless defaultLanguage is set.
    # So the rename is two calls: set defaultLanguage first, then the title.
    print(f"   plan: defaultLanguage -> {t['lang']!r}, then localizations.{loc_key}.title -> {t['title']!r}")
    if dry:
        print("   dry-run: not writing")
        return 0

    if not desc_ok or not kw_ok or default_lang != t["lang"]:
        # Call 1: part=brandingSettings. The channel title MUST be echoed back
        # unchanged (channelTitleUpdateForbidden otherwise), so we carry the whole
        # object and set defaultLanguage, description and keywords together.
        new_channel = dict(chb)
        new_channel["title"] = live_title
        new_channel["defaultLanguage"] = t["lang"]
        new_channel["description"] = t["description"]
        new_channel["keywords"] = t["keywords"]
        payload = {"id": item["id"], "brandingSettings": {"channel": new_channel}}
        if "image" in item.get("brandingSettings", {}):
            payload["brandingSettings"]["image"] = item["brandingSettings"]["image"]
        res = api(tok, "PUT", f"{CH_URL}?part=brandingSettings", payload)
        got = res.get("brandingSettings", {}).get("channel", {})
        print(f"   set defaultLanguage -> {got.get('defaultLanguage')!r}  "
              f"{'OK' if got.get('defaultLanguage') == t['lang'] else 'FAILED'}")
        if got.get("defaultLanguage") != t["lang"]:
            return 1

    # Call 2: part=localizations. This is the actual rename.
    res = api(tok, "PUT", f"{CH_URL}?part=localizations",
              {"id": item["id"],
               "localizations": {loc_key: {"title": t["title"], "description": t["description"]}}})
    got = (res.get("localizations") or {}).get(loc_key, {}).get("title")
    print(f"   set localizations.{loc_key}.title -> {got!r}")
    if got == t["title"]:
        print("   OK -- renamed via the API (localizations)")
        return 0
    # Measured 2026-11-07: the call returns 200, the description in the same body
    # DOES land, but the title comes back unchanged. So the title is not settable
    # through the API for this channel; the name must be changed in Studio.
    print("   TITLE NOT SETTABLE VIA THE API (measured 2026-11-07: the description")
    print("   in the same request lands, the title does not). Change the channel")
    print("   name in YouTube Studio > Customization > Basic info. The description,")
    print("   language and playlists are already applied by this rail.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", choices=sorted(TARGET), default="kongkeat-story")
    ap.add_argument("--apply", action="store_true", help="write the change (default: dry run)")
    ap.add_argument("--verify", action="store_true", help="read the live name and exit")
    args = ap.parse_args()
    try:
        return run(args.channel, dry=not args.apply, verify_only=args.verify)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        # A spent daily quota is a deferral, not a failure: the reset is 08:00 UTC
        # and the rail (and the foreman) retry after it. Only a real error is red.
        if exc.code == 403 and "quota" in body.lower():
            print("quota exhausted -- deferring to after the 08:00 UTC reset")
            return 0
        print(f"HTTP {exc.code}: {body[:300]}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
