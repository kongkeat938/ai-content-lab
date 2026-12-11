"""Report how one published clip performed: reach, reaction, and subscriber effect.

YouTube Analytics lags 24-72h, so a clip published today reports zeros — run this
daily rather than once, and read the trend instead of the first reading.
"""
import argparse, datetime, json, os, pathlib, urllib.parse, urllib.request

CHANNELS = {"ch1": "YT_CH1_REFRESH_TOKEN", "ch2": "YT_CH2_REFRESH_TOKEN",
            "ch3": "YT_CH3_REFRESH_TOKEN", "ch4": "YT_CH4_REFRESH_TOKEN"}
METRICS = ("views,likes,comments,subscribersGained,subscribersLost,"
           "estimatedMinutesWatched,averageViewDuration,averageViewPercentage")


def token(env):
    body = urllib.parse.urlencode(dict(
        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
        refresh_token=os.environ[env], grant_type="refresh_token")).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request(
        "https://oauth2.googleapis.com/token", data=body)))["access_token"]


def api(url, tok):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--channel", default="ch1", choices=sorted(CHANNELS))
    ap.add_argument("--out-dir", default="content/clip_reports")
    a = ap.parse_args()

    tok = token(CHANNELS[a.channel])
    stats = api(f"https://www.googleapis.com/youtube/v3/videos?part=statistics,snippet,status&id={a.video}", tok)
    if not stats["items"]:
        raise SystemExit(f"video {a.video} not visible to {a.channel}")
    item = stats["items"][0]

    today = datetime.date.today()
    start = today - datetime.timedelta(days=90)
    q = urllib.parse.urlencode(dict(
        ids="channel==MINE", startDate=start.isoformat(), endDate=today.isoformat(),
        metrics=METRICS, filters=f"video=={a.video}"))
    try:
        rows = api(f"https://youtubeanalytics.googleapis.com/v2/reports?{q}", tok)
        cols = [c["name"] for c in rows.get("columnHeaders", [])]
        analytics = dict(zip(cols, (rows.get("rows") or [[None] * len(cols)])[0]))
    except Exception as e:
        analytics = {"error": f"{type(e).__name__}: {e}"}

    report = {"video": a.video, "channel": a.channel, "checked": datetime.datetime.now().isoformat(timespec="seconds"),
              "title": item["snippet"]["title"], "privacy": item["status"]["privacyStatus"],
              "published": item["snippet"].get("publishedAt"),
              "statistics": item["statistics"], "analytics": analytics}
    out = pathlib.Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.video}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))

    v = int(item["statistics"].get("viewCount", 0))
    likes = int(item["statistics"].get("likeCount", 0))
    subs = analytics.get("subscribersGained")
    print(f"{a.video} | {report['privacy']} | views {v} | likes {likes} | subsGained {subs}")
    if v >= 20:
        print(f"  like-rate {likes / v:.1%}")


if __name__ == "__main__":
    main()
