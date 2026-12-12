"""Fetch high-resolution public-domain photos from Wikimedia Commons.

Openverse proxies most results at ~1024px, which cannot fill a 4K frame.
Commons serves the real originals, so this is the only source we use for 4K stills.
"""
import argparse, json, pathlib, urllib.parse, urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "ai-content-lab/1.0 (dharma channel art)"}


def search(query, limit, min_width, thumb_width):
    params = dict(action="query", generator="search", gsrsearch=f"filetype:bitmap {query}",
                  gsrnamespace="6", gsrlimit=str(limit * 3), prop="imageinfo",
                  iiprop="url|size|extmetadata", format="json")
    if thumb_width > 0:
        params["iiurlwidth"] = str(thumb_width)
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers=UA)
    pages = json.load(urllib.request.urlopen(req, timeout=60)).get("query", {}).get("pages", {})
    out = []
    for page in pages.values():
        info = page["imageinfo"][0]
        if info["width"] < min_width:
            continue
        # The original, not a thumbnail: a 3840px thumbnail cannot fill a
        # 2160x3840 portrait crop without upscaling.
        out.append(dict(title=page["title"], url=info["url"] if thumb_width <= 0 else (info.get("thumburl") or info["url"]),
                        width=info["width"], height=info["height"],
                        license=info.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "?"),
                        page=info.get("descriptionurl", "")))
        if len(out) >= limit:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("queries_json")
    ap.add_argument("out_dir")
    ap.add_argument("--limit", type=int, default=4)
    ap.add_argument("--min-width", type=int, default=3000)
    ap.add_argument("--thumb-width", type=int, default=3000)
    a = ap.parse_args()

    out = pathlib.Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    credits = {}
    for qi, query in enumerate(json.loads(pathlib.Path(a.queries_json).read_text())):
        print(f"[{query}]")
        for ri, r in enumerate(search(query, a.limit, a.min_width, a.thumb_width)):
            name = f"c{qi:02d}_{ri:02d}.jpg"
            try:
                blob = urllib.request.urlopen(urllib.request.Request(r["url"], headers=UA), timeout=120).read()
            except Exception as e:
                print(f"  skip {name}: {type(e).__name__}")
                continue
            (out / name).write_bytes(blob)
            credits[name] = {k: r[k] for k in ("title", "license", "page", "width", "height")}
            print(f"  {name} {r['width']}x{r['height']} {len(blob)//1024}KB {r['license']}")
    (out / "credits.json").write_text(json.dumps(credits, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
