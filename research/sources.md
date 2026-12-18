# Loupe: new anonymous image sources (live-tested 2026-12-18)

All tests: curl_cffi `impersonate="chrome"` from this PC, no logins, no personal keys. Queries: Q1 "cyberpunk city night", Q2 "golden retriever puppy". "n" is the number of image results in the first response unless stated. Tag-based sites (boorus, Mastodon) cannot take a phrase, so the tag used is given. Scripts and raw bodies: scratchpad `probe.py` to `probe4.py` (temporary).

What I did not do: read the terms of service of each site (notes below say where a claim comes from), load-test rate limits, or test more than one page deep except where stated. Coverage is not comprehensive.

## Results table

| Source | Anon works | Q1 | Q2 | Paging | Max size | Licence | Notes |
|---|---|---|---|---|---|---|---|
| Bluesky `api.bsky.app` searchPosts | yes (200) | 54 imgs / 100 posts | 44 imgs / 100 posts | `cursor` | `feed_fullsize` (original upload, up to 2000px) | none, user content | `public.api.bsky.app` now answers 403; `api.bsky.app` works. Full-text search, `sort=top` works (63 imgs). No rate-limit headers sent. |
| Reddit via Arctic Shift | yes (200), with conditions | tag-free: subreddit=Cyberpunk: 24 img posts / 100 | subreddit=goldenretrievers, after=2026-11-01: 47 / 100; +title=puppy: 27 / 100 | `after`/`before` dates, `limit` max 100 | i.redd.it originals | none, user content | `title` or `query` alone: 400 "'title' query parameter requires one of: author, subreddit". No cross-subreddit search. Without a date window it often returns 422 "Timeout. Maybe slow down a bit". README: "No uptime or performance guarantees". |
| Mastodon tag timeline (mastodon.social, mas.to, mastodon.online) | yes (200) | #cyberpunk: 56 media / 40 posts | #goldenretriever: 41 / 40 | `Link` header `max_id` | original (seen 2520x3290) | none, user content | Header `x-ratelimit-limit: 300` per 5 min. mastodon.art and mstdn.social: 422 "requires an authenticated user". One tag per call. Federated, so instances overlap. |
| Pixelfed (pixelfed.social) | no (401 "Unauthenticated") | 0 | 0 | | | | Pixelfed posts still reach Mastodon tag timelines through federation. |
| Lemmy search API | yes (200), slow | lemmy.world: 32 img posts / 50 | lemmy.world timed out at 25 s; lemmy.ml: 16 img / 50 | `page` | link target (often i.imgur, pictrs) | none | Slow instances; small volume. |
| Danbooru posts.json | yes (200) only with a plain non-browser UA | tag cyberpunk + rating:general: 100 | tag dog: 100 | `page` | up to 7000px seen | none (fan art) | With Chrome impersonation: 403 Cloudflare challenge. With `User-Agent: Loupe/0.1 (...)`: 200. Anonymous limit 2 tags per query (known Danbooru rule, not re-checked). |
| Konachan.net (safe) | yes (200) | tag cyberpunk: 0; tags city night: 100 | tag dog: 100 | `page` | 5760x3240 seen | none | Tag-based; needs phrase-to-tag mapping. |
| Yande.re | yes (200) | cyberpunk: 0 | dog: 0; landscape: 100 | `page` | large originals | none | Anime wallpaper scans; tag-sparse for real-world subjects. |
| e926 (safe e621) | yes (200), needs custom UA | tag cyberpunk: 100 | tag golden_retriever: 100 | `page` | `files.original` (JSON key is `files`, not `file`) | none | Furry art focus. |
| ArtStation `api/v2/search/projects.json` (GET) | yes (200) | 50 projects/page, total 476 | 45 image URLs | `page`, `per_page` 50, page 2 ok | project JSON `assets[].image_url`, 5175px seen | all rights reserved | Correction to the 2026-12-18 blocked list: this GET endpoint works anonymously. Full images need one extra call per project (`/projects/<hash_id>.json`). |
| Daum (Kakao) images | yes (200) | 80 original URLs | 80 | `page=2` gave 80 more | originals (web) | web, unknown | Korean web index, so low overlap with Bing/Yandex. HTML with `originalUrl`/`imgurl` fields. |
| Naver images (HTML) | partial (200) | 94 URLs | 95 | not tested | mostly `search.pstatic.net/sunny/?src=<original>` proxies plus Getty previews | web, unknown | JSON endpoint `s.search.naver.com/p/c/image/search.naver` 404. Originals recoverable from the `src=` parameter. |
| Ecosia images | yes (200) | 22 | 24 | not tested | original links in `<a href>` | web, unknown | Page 1 only tested. |
| Bing `/images/async` | flaky (200) | 31 `murl` once, 1 once (unrelated) | 25 | `first=` returned the same 25 on pages 2 and 3 | originals (`murl`) | web, unknown | Relevance for Q1 was poor (machine parts, TV posters). Golden retriever results were correct. Possible repair for Loupe's empty Bing lane, page 1 only. |
| Yahoo images | no useful data (200) | 0 originals | 0 | | Bing thumbnails only (`tse*.mm.bing.net`) | | Yahoo is Bing-powered and the HTML only carries thumbnails. |
| Art Institute of Chicago API | yes (200) | 97 with `image_id` | 91 | `page`, `limit` 100 | IIIF 843px wide (1686 = 403) | `is_public_domain` (64 of 100 on "dog" p2 were PD, CC0) | Header `x-ratelimit-limit: 60`. |
| Met Museum v1.1 search | yes (200) | "night": total 2154 IDs | "puppy": total 73 | `offset` + `limit` (works) | `primaryImage` original (e.g. DP324600.jpg) | `isPublicDomain` | v1 search answers 410: "retired on 2026-10-01 ... use /public/collection/v1.1/search". One object call per image. I tested the last word only. |
| Cleveland Museum Open Access | yes (200) | phrase: 0; "city night": 28 | phrase: 0; "dog": 100 | `skip`, `limit` | `images.web` jpg, `images.full` is .tif | `cc0=1` filter | Multi-word phrases fail; needs short keywords. |
| Smithsonian Open Access (`DEMO_KEY`) | yes (200) | 0 | 0; "dog": 100 rows of 8639 | `start`, `rows` | varies (ids.si.edu) | CC0 items flagged | `DEMO_KEY` is api.data.gov's shared no-signup key with low limits (limit not verified today). |
| NASA Images API | yes (200) | 0; "city lights night": 100 of 201 | 0 | `page` | `~orig.jpg` via asset JSON | mostly public domain | No hits for these queries; good for space/earth topics. |
| Europeana (`api2demo`) | yes (200) | 0 | 1; "dog": 100 of 30679 | `cursor` or `start` | `edmIsShownBy` (often 1200px+) | `reusability=open` filter, per-item rights URL | Demo key is public. |
| Rijksmuseum Data Services | yes (200) | "night": ids (n~92 links) | "puppy": 7 | `next` link | needs per-object Linked Art resolution | public domain | Heavy: 2 extra calls per image. |
| iNaturalist API | yes (200) | 0 | text 0; `taxon_name=Canis familiaris`: 50 obs, 6041 total | `page`, `per_page` 200 | `original.jpg` (3.3 MB seen) | per-photo `license_code`, `photo_license` filter | Only for living things; needs taxon mapping. |
| WikiArt `api/2/PaintingSearch` | yes (200) | not run | "dog": 60 | `paginationToken`, `hasMore` | `!Large.jpg`, strip suffix for original | mixed, mostly PD old art | Not tested with Q1/Q2 phrases. |
| StockSnap API | yes (200) | 40 | 40 | `/desc/<page>`, `nextPage` | `cdn.stocksnap.io/img-thumbs/960w/<id>.jpg` (200); `img_width` up to camera size | CC0 | Clean JSON. |
| Burst (Shopify) | yes (200) | ~33 relevant of 113 URLs | ~30 relevant of 110 | `page=2` ok | `?width=4460` gave 1.09 MB | free (Burst licence) | Page includes 70+ site-chrome images; filter by grid container. |
| Vecteezy | yes (200) | slug URL 404; `?qterm=` 91 | 40 | not tested | `previews/.../large_2x/` (200) | Free licence with attribution, Pro items mixed in | No Cloudflare wall today. |
| Civitai images API | yes (200) | 100 (no text query) | 100 | `cursor` | `original=true` | AI images | No search parameter; only sort/model filters. Low fit. |
| Pikwizard | weak (200) | 137 URLs | 137 | | 480px small thumbs; Shutterstock ads mixed in | | Low value. |
| VSCO | weak (200) | 14 | 14 | | `responsiveUrl` | | Low volume. |
| Kaboompics, Cosmos.so, Lummi | no (JS-only) | 2-3 | 2-3 | | | | Grid rendered by JS. |
| Behance | no (403) | | | | | | |
| Dribbble | no (202 bot challenge) | | | | | | |
| Unsplash napi | no (403) | | | | | | Still blocked. |
| Baidu acjson | no (200 `"Forbid spider access"`) | | | | | | |
| Sogou napi | no (200 `"info":"forbid"`) | | | | | | |
| Seznam | no (429) | | | | | | |
| Qwant API | no (403 `error_code 50`) | | | | | | |
| Mojeek | no (captcha) | | | | | | |
| Startpage | no (0 images, needs JS token) | | | | | | |
| Dogpile | no (202 challenge) | | | | | | |
| Library of Congress | no (403 Cloudflare) | | | | | | |
| FurAffinity | no (403 Cloudflare) | | | | | | |
| Giphy beta key | no (403 "BANNED") | | | | | | |
| Tenor v1 public key | no (403) | | | | | | |
| Freepik | no (2.4 KB bot page) | | | | | | |
| 500px | no (SPA HTML instead of JSON) | | | | | | |
| Are.na | no (v2 403 "deprecated", v3 401 "Authentication required") | | | | | | |
| Picryl | no (403 Cloudflare) | | | | | | |
| Newgrounds art | no (403) | | | | | | |
| e-shuushuu | not settled (404 on my URL) | | | | | | Wrong path guess, not retried. |

## "Find more like this image" (reverse / visual search by URL)

Test image: a golden retriever puppy pin (`i.pinimg.com/originals/09/69/e5/...jpg`).

| Engine | Works anon | Result |
|---|---|---|
| Yandex `images/search?rpt=imageview&url=<url>&cbir_page=similar` | yes (200, no captcha) | 40 similar images per page as `origUrl` (all golden retrievers). The page without `cbir_page` lists 51 sites carrying the same image (`originalImage`), useful for "find a bigger copy". Best choice. |
| TinEye `tineye.com/api/v1/result_json/?url=<url>` | yes (200) | 129 exact matches, 10 per page, each with `image_url`, `width`, `height`, `backlinks`. Copies only, not lookalikes. This is the website's internal endpoint; TinEye sells an official API, so automated use is likely against its terms (not read). Use sparingly or not at all. |
| Bing `images/search?view=detailv2&iss=sbi&q=imgurl:<url>` | no | 200 with 300 `murl`, but they were rainforest photos, unrelated to the dog. |
| Google Lens `uploadbyurl` | no | 200 but JS-only, 0 image URLs in the HTML. |
| SauceNAO | no | 403 Cloudflare. |
| IQDB | 200 but anime only | No match for a photo; could work for anime art. |
| Pinterest related pins | no | Anonymous search now returns obfuscated ids (`node_id` = `Pin:e1_...`), and `RelatedModulesResource` / `RelatedPinFeedResource` answer 404 for them. |

Also usable for "more like this" without an image engine: re-search with the source's own tags (Danbooru/Konachan tags, Mastodon hashtags, ArtStation project tags, Pinterest `grid_title`).

## Parse sketches (working sources)

Bluesky:
```python
r = get("https://api.bsky.app/xrpc/app.bsky.feed.searchPosts", params={"q": q, "limit": 100, "cursor": cur})
j = r.json(); cur = j.get("cursor")
for p in j["posts"]:
    e = p.get("embed") or {}
    imgs = e.get("images") or ((e.get("media") or {}).get("images") or [])   # recordWithMedia
    for i in imgs:
        yield i["fullsize"], i.get("alt"), f"https://bsky.app/profile/{p['author']['handle']}/post/{p['uri'].split('/')[-1]}"
```

Reddit via Arctic Shift:
```python
r = get("https://arctic-shift.photon-reddit.com/api/posts/search",
        params={"subreddit": sub, "title": word, "limit": 100, "after": "2026-01-01", "before": before})
for p in r.json()["data"] or []:
    u = p.get("url") or ""
    if re.search(r"i\.redd\.it|i\.imgur\.com", u): yield u, p["title"], "https://reddit.com" + p["permalink"]
    for m in (p.get("media_metadata") or {}).values():          # galleries
        if m.get("s", {}).get("u"): yield html.unescape(m["s"]["u"]), p["title"], p["permalink"]
before = min(p["created_utc"] for p in r.json()["data"])        # next page
```

Mastodon tag timeline:
```python
for inst in ("mastodon.social", "mas.to", "mastodon.online"):
    r = get(f"https://{inst}/api/v1/timelines/tag/{tag}", params={"limit": 40, "only_media": "true", "max_id": max_id})
    for s in r.json():
        for m in s["media_attachments"]:
            if m["type"] == "image": yield m.get("remote_url") or m["url"], m.get("description"), s["url"]
    max_id = r.json()[-1]["id"]     # dedupe across instances by s["uri"]
```

Lemmy:
```python
r = get(f"https://{inst}/api/v3/search", params={"q": q, "type_": "Posts", "limit": 50, "page": n, "sort": "TopAll"}, timeout=40)
for p in r.json()["posts"]:
    u = p["post"].get("url") or ""
    if re.search(r"\.(jpe?g|png|webp|gif)(\?|$)", u, re.I): yield u, p["post"]["name"], p["post"]["ap_id"]
```

Danbooru (plain UA, not Chrome impersonation):
```python
r = requests.get("https://danbooru.donmai.us/posts.json", params={"tags": f"rating:general {tag}", "limit": 100, "page": n},
                 headers={"User-Agent": "Loupe/0.1 (bulk image finder)"})
for p in r.json():
    if p.get("file_url"): yield p["file_url"], p["image_width"], p["image_height"], p["tag_string"]
```

Konachan.net / Yande.re (same Moebooru format):
```python
r = get(f"https://{host}/post.json", params={"tags": f"{tags} rating:safe", "limit": 100, "page": n})
for p in r.json():
    yield p["file_url"], p["width"], p["height"], p["tags"]
```

e926:
```python
r = requests.get("https://e926.net/posts.json", params={"tags": tag, "limit": 100, "page": n},
                 headers={"User-Agent": "Loupe/0.1 (bulk image finder)"})
j = r.json(); posts = j if isinstance(j, list) else j["posts"]
for p in posts:
    f = p.get("files") or p.get("file") or {}
    o = f.get("original") or f
    if o.get("url"): yield o["url"], o.get("width"), o.get("height")
```

ArtStation:
```python
r = get("https://www.artstation.com/api/v2/search/projects.json", params={"query": q, "page": n, "per_page": 50})
for pr in r.json()["data"]:
    d = get(f"https://www.artstation.com/projects/{pr['hash_id']}.json").json()
    for a in d["assets"]:
        if a.get("has_image") and a.get("asset_type") == "image":
            yield a["image_url"].replace("/large/", "/4k/"), a["width"], a["height"], pr["url"]   # fall back to /large/ on 404
```

Daum:
```python
t = get("https://search.daum.net/search", params={"w": "img", "q": q, "page": n}).text
for u in dict.fromkeys(re.findall(r'(?:originalUrl|imgurl)\s*[:=]\s*"([^"]+)"', t)):
    yield html.unescape(u)
```

Naver (HTML):
```python
t = get("https://search.naver.com/search.naver", params={"where": "image", "query": q}).text.replace("\\/", "/")
for u in set(re.findall(r'https://search\.pstatic\.net/sunny/\?src=([^"&]+)', t)):
    yield unquote(u)      # original behind the proxy
```

Ecosia:
```python
t = get("https://www.ecosia.org/images", params={"q": q}).text
for u in dict.fromkeys(re.findall(r'class="image-result__link-wrapper"[^>]*><a href="([^"]+)"', t)):
    yield html.unescape(u)
```

Bing async (page 1, flaky):
```python
t = get("https://www.bing.com/images/async", params={"q": q, "first": 1, "count": 35, "mmasync": 1}).text
for m in re.findall(r'murl&quot;:&quot;(.*?)&quot;', t):
    yield html.unescape(m).encode().decode("unicode_escape")
```

Art Institute of Chicago:
```python
r = get("https://api.artic.edu/api/v1/artworks/search", params={"q": q, "limit": 100, "page": n,
        "fields": "id,title,image_id,is_public_domain,artist_title"})
for a in r.json()["data"]:
    if a.get("image_id"):
        yield f"https://www.artic.edu/iiif/2/{a['image_id']}/full/843,/0/default.jpg", a["title"], a["is_public_domain"]
```

Met Museum v1.1:
```python
ids = get("https://collectionapi.metmuseum.org/public/collection/v1.1/search",
          params={"q": q, "hasImages": "true", "limit": 50, "offset": off}).json()["objectIDs"] or []
for i in ids:
    o = get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{i}").json()
    if o.get("primaryImage"): yield o["primaryImage"], o["title"], o["isPublicDomain"]
```

Cleveland Museum:
```python
r = get("https://openaccess-api.clevelandart.org/api/artworks/", params={"q": short_q, "has_image": 1, "cc0": 1, "limit": 100, "skip": off})
for a in r.json()["data"]:
    im = (a.get("images") or {}).get("print") or (a.get("images") or {}).get("web")
    if im: yield im["url"], a["title"], "CC0"
```

Smithsonian (DEMO_KEY):
```python
r = get("https://api.si.edu/openaccess/api/v1.0/search", params={"q": q, "api_key": "DEMO_KEY", "rows": 100, "start": off})
for row in r.json()["response"]["rows"]:
    for m in (((row.get("content") or {}).get("descriptiveNonRepeating") or {}).get("online_media") or {}).get("media", []):
        if m.get("type") == "Images": yield m["content"], row["title"], (m.get("usage") or {}).get("access")
```

NASA Images:
```python
j = get("https://images-api.nasa.gov/search", params={"q": q, "media_type": "image", "page": n}).json()["collection"]
for it in j["items"]:
    assets = get(it["href"]).json()                       # list of renditions
    orig = next((u for u in assets if "~orig." in u), assets[0])
    yield orig, it["data"][0]["title"], "NASA (generally public domain)"
```

Europeana (api2demo):
```python
r = get("https://api.europeana.eu/record/v2/search.json", params={"wskey": "api2demo", "query": q, "media": "true",
        "qf": "TYPE:IMAGE", "reusability": "open", "rows": 100, "cursor": cur or "*"})
j = r.json(); cur = j.get("nextCursor")
for it in j["items"]:
    u = (it.get("edmIsShownBy") or it.get("edmPreview") or [None])[0]
    if u: yield u, (it.get("title") or [""])[0], (it.get("rights") or [""])[0]
```

iNaturalist:
```python
r = get("https://api.inaturalist.org/v1/observations", params={"taxon_name": taxon, "photos": "true", "per_page": 200,
        "page": n, "photo_license": "cc0,cc-by,cc-by-sa", "quality_grade": "research"})
for o in r.json()["results"]:
    for ph in o["photos"]:
        yield ph["url"].replace("/square.", "/original."), ph.get("license_code"), ph.get("attribution")
```

WikiArt:
```python
r = get("https://www.wikiart.org/en/api/2/PaintingSearch", params={"term": q, "paginationToken": tok})
j = r.json(); tok = j.get("paginationToken") if j.get("hasMore") else None
for p in j["data"]:
    yield p["image"].split("!")[0], p["width"], p["height"], f"{p['artistName']}: {p['title']}"
```

StockSnap:
```python
r = get(f"https://stocksnap.io/api/search-photos/{quote(q)}/relevance/desc/{n}")
for p in r.json()["results"]:
    yield f"https://cdn.stocksnap.io/img-thumbs/960w/{p['img_id']}.jpg", p["img_width"], p["img_height"], "CC0"
```

Burst:
```python
t = get("https://www.shopify.com/stock-photos/photos/search", params={"q": q, "page": n}).text
grid = t.split('class="grid', 1)[-1]                       # skip header and nav images
for slug in dict.fromkeys(re.findall(r"https://burst\.shopifycdn\.com/photos/([a-z0-9-]+)\.jpg", grid)):
    yield f"https://burst.shopifycdn.com/photos/{slug}.jpg?width=4460&format=pjpg&exif=0&iptc=0"
```

Vecteezy:
```python
t = get("https://www.vecteezy.com/free-photos", params={"qterm": q.replace(" ", "-")}).text
for u in dict.fromkeys(re.findall(r"https://static\.vecteezy\.com/system/resources/thumbnails/[^\"' ]+?\.jpg", t)):
    yield re.sub(r"/(small_2x|small)/", "/large_2x/", u.replace("/thumbnails/", "/previews/"))
```

Yandex "more like this":
```python
t = html.unescape(get("https://yandex.com/images/search", params={"rpt": "imageview", "url": img_url, "cbir_page": "similar"}).text)
for u in dict.fromkeys(re.findall(r'"origUrl":"([^"]+)"', t)):
    yield u
# bigger copies of the same image: same call without cbir_page, regex r'"originalImage":\{"url":"([^"]+)"'
```

## Ranked: what to add first

1. **Bluesky search** (`api.bsky.app`). Real full-text search, about 50 fresh images per call, user uploads nobody else indexes, cursor paging. Lowest overlap with everything Loupe has.
2. **Yandex "more like this"** (`cbir_page=similar`). 40 relevant lookalikes per call, no captcha today. Powers the "find more like this image" button and "find a bigger copy".
3. **ArtStation search**. High-res art (5000px seen) that Pinterest only shows as reposts. It was on the blocked list, but this GET endpoint works.
4. **Reddit via Arctic Shift**. Huge pool of i.redd.it originals. Needs a subreddit picker (keyword to subreddit list) and a date window to avoid the timeout; that extra logic is the cost.
5. **Danbooru + Konachan + Yande.re + e926** as one "booru pack" next to Safebooru. Huge originals, tag search. Needs phrase-to-tag mapping. Danbooru must use a plain UA, not Chrome impersonation.
6. **Daum**. A Korean web index with 80 originals per page and working paging, so it adds pages Bing/Yandex miss.
7. **Mastodon tag timelines** (3 instances, dedupe by `uri`). Also brings in Pixelfed posts through federation.
8. **Museum pack**: AIC, Met v1.1, Cleveland, Europeana, Smithsonian DEMO_KEY, NASA, WikiArt, Rijksmuseum. Licence-clean (CC0/PD flags), a "public domain only" mode. Low volume for modern topics.
9. **iNaturalist** for animals and plants, with per-photo licences.
10. **StockSnap, Burst, Vecteezy**. Free stock; moderate overlap with Pexels/Pixabay.
11. Low value, add last or never: Ecosia, Naver, Bing async (only as a repair for the empty Bing lane), Lemmy, VSCO, Pikwizard, Civitai.

Correction to the earlier blocked list: ArtStation (this GET endpoint) and Danbooru (with a plain UA) both work anonymously today. Also check Loupe's Met source if it has one: Met's v1 search has answered 410 since 2026-10-01.
