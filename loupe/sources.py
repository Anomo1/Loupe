"""Image sources. Each source is an async generator of pages; each page is a list of Candidate.

A source raises SourceError with a short human reason when it is blocked or broken; the run
controller marks it and pages the other sources deeper.
"""
import asyncio
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse as up
from dataclasses import dataclass, field

from . import pages
from .store import INSTALLED


class SourceError(Exception):
    pass


def _nothing(name, r):
    """What to tell when a site answered without pictures."""
    return SourceError(f"{name} gave no results" + ("" if r.status_code == 200 else f" (HTTP {r.status_code})"))


@dataclass
class Candidate:
    url: str
    source: str
    page: str = ""
    title: str = ""
    thumb: str = ""
    width: int = 0
    height: int = 0
    referer: str = ""
    license: str = ""
    author: str = ""
    ai: bool = False
    preview: str = ""   # a smaller copy (roughly 400 to 1000 px) to judge before downloading the original
    extra: dict = field(default_factory=dict)


def _q(s):
    return up.quote(s)


def _clean(s, n=200):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()[:n]


def _json(r, name):
    if r.status_code == 429 or r.status_code >= 500:  # some say so in tidy JSON, which looked like "no results"
        raise SourceError(f"{name} is too busy or answers no more questions for now. Try again later.")
    try:
        return r.json()
    except Exception:
        raise SourceError(f"{name} answered HTTP {r.status_code} without data")


# ---------------------------------------------------------------- Pinterest
async def pinterest(net, q, opts):
    H = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json",
         "X-Pinterest-PWS-Handler": "www/search/[scope].js"}
    bookmark = None
    for _ in range(40):
        data = {"options": {"query": q, "scope": "pins", "page_size": 50,
                            "bookmarks": [bookmark] if bookmark else []}, "context": {}}
        r = await net.get("https://www.pinterest.com/resource/BaseSearchResource/get/",
                          params={"source_url": "/search/pins/?q=" + _q(q), "data": json.dumps(data)}, headers=H)
        j = _json(r, "Pinterest")
        rr = j.get("resource_response") or {}
        res = (rr.get("data") or {}).get("results") or []
        out = []
        for p in res:
            im = (p.get("images") or {})
            o = im.get("orig") or im.get("736x") or {}
            if not o.get("url") or p.get("is_promoted"):
                continue
            out.append(Candidate(
                url=o["url"], source="pinterest", page=f"https://www.pinterest.com/pin/{p.get('id')}/",
                title=_clean(p.get("grid_title") or p.get("title") or p.get("description") or p.get("auto_alt_text")),
                thumb=(im.get("236x") or {}).get("url", ""), width=o.get("width") or 0, height=o.get("height") or 0,
                referer="https://www.pinterest.com/",
                preview=(im.get("474x") or {}).get("url", "") if (o.get("width") or 0) > 600 else ""))
        yield out
        bookmark = rr.get("bookmark")
        if not res or not bookmark or bookmark == "-end-":
            return


# ---------------------------------------------------------------- Bing (web-wide, site: capable)
_BING_M = re.compile(r'\bm="(\{[^"]*?murl[^"]*?\})"')


def _bing_parse(text):
    out = []
    for raw in _BING_M.findall(text):
        try:
            m = json.loads(html.unescape(raw))
        except ValueError:
            continue
        if m.get("murl"):
            out.append(Candidate(url=m["murl"], source="bing", page=m.get("purl", ""), title=_clean(m.get("t")),
                                 thumb=m.get("turl", ""), referer=m.get("purl", "")))
    return out


async def bing(net, q, opts, name="bing"):
    safe = "Strict" if opts.get("safe", True) else "Off"
    cookies = {"SRCHHPGUSR": f"ADLT={safe.upper()}"}
    r = await net.get("https://www.bing.com/images/search", params={"q": q, "first": 1, "adlt": safe.lower()}, cookies=cookies)
    first = _bing_parse(r.text)
    if not first:
        raise _nothing("Bing", r)
    for c in first:
        c.source = name
    yield first
    seen = len(first)
    for _ in range(30):
        r = await net.get("https://www.bing.com/images/async",
                          params={"q": q, "first": seen + 1, "count": 35, "mmasync": 1, "adlt": safe.lower()}, cookies=cookies)
        page = _bing_parse(r.text)
        if not page:
            return
        for c in page:
            c.source = name
        seen += len(page)
        yield page


# ---------------------------------------------------------------- Yandex
_YX = re.compile(r'"origWidth":(\d+),"origHeight":(\d+),"origUrl":"([^"]+)"')


async def yandex(net, q, opts, name="yandex"):
    for p in range(0, 15):
        params = {"text": q, "p": p}
        if opts.get("safe", True):
            params["family"] = "yes"
        r = await net.get("https://yandex.com/images/search", params=params)
        if "showcaptcha" in str(r.url) or "captcha" in str(r.url):
            if p == 0:
                raise SourceError("Yandex asked for a captcha")
            return
        t = html.unescape(r.text)
        out, seen = [], set()
        for w, h, u in _YX.findall(t):
            u = u.replace("\\/", "/")
            if u in seen:
                continue
            seen.add(u)
            out.append(Candidate(url=u, source=name, width=int(w), height=int(h)))
        if not out:
            for u in re.findall(r'"origUrl":"([^"]+)"', t):
                if u not in seen:
                    seen.add(u)
                    out.append(Candidate(url=u.replace("\\/", "/"), source=name))
        if not out:
            if p == 0:
                raise SourceError(f"Yandex page had no images (HTTP {r.status_code})")
            return
        yield out


# ---------------------------------------------------------------- Brave
async def brave(net, q, opts):
    params = {"q": q}
    if opts.get("safe", True):
        params["safesearch"] = "strict"
    r = await net.get("https://search.brave.com/images", params=params)
    urls = re.findall(r'properties:\{url:"([^"]+)"', r.text)
    if not urls:
        raise _nothing("Brave", r)
    seen, out = set(), []
    for u in urls:
        u = u.encode().decode("unicode_escape", "ignore") if "\\u" in u else u
        if u not in seen:
            seen.add(u)
            out.append(Candidate(url=u, source="brave"))
    yield out


# ---------------------------------------------------------------- Tumblr
_TUMBLR = re.compile(r'https://64\.media\.tumblr\.com/([0-9a-f]+)/([\w-]+)/s(\d+)x(\d+)/([\w-]+)\.(jpg|jpeg|png|webp|gif)')


async def tumblr(net, q, opts):
    r = await net.get("https://www.tumblr.com/search/" + _q(q))
    best, small = {}, {}
    for a, b, w, h, f, ext in _TUMBLR.findall(r.text):
        key = (a, b)
        w, h = int(w), int(h)
        u = f"https://64.media.tumblr.com/{a}/{b}/s{w}x{h}/{f}.{ext}"
        if key not in best or w > best[key][0]:
            best[key] = (w, h, u)
        if w >= 400 and (key not in small or w < small[key][0]):
            small[key] = (w, u)
    if not best:
        raise _nothing("Tumblr", r)
    yield [Candidate(url=u, source="tumblr", width=w, height=h, referer="https://www.tumblr.com/",
                     preview=small[k][1] if k in small and small[k][1] != u else "")
           for k, (w, h, u) in best.items() if w >= 400]


# ---------------------------------------------------------------- Flickr
_FL_ORDER = "khlbczn"  # largest first among public suffixes


async def flickr(net, q, opts):
    for page in range(1, 20):
        params = {"text": q, "page": page}
        if opts.get("safe", True):
            params["safe_search"] = 1
        r = await net.get("https://www.flickr.com/search/", params=params)
        urls = [u.replace("\\/", "/") for u in re.findall(r'"displayUrl":"(.*?)"', r.text)]
        by_id, prev = {}, {}
        for u in urls:
            m = re.search(r"/(\d+)_([0-9a-f]+)(?:_([a-z]))?\.(jpg|png)", u)
            if not m:
                continue
            pid, suf = m.group(1), m.group(3) or "z"
            u = "https:" + u if u.startswith("//") else u
            rank = _FL_ORDER.find(suf) if suf in _FL_ORDER else 99
            if pid not in by_id or rank < by_id[pid][0]:
                by_id[pid] = (rank, u)
            if suf in ("z", "c"):
                prev[pid] = u
        if not by_id:
            if page == 1:
                raise _nothing("Flickr", r)
            return
        yield [Candidate(url=u, source="flickr", referer="https://www.flickr.com/", preview=prev.get(pid, "") if prev.get(pid) != u else "")
               for pid, (rank, u) in by_id.items() if rank < 99]


# ---------------------------------------------------------------- DeviantArt
async def deviantart(net, q, opts):
    seen = set()
    for page in range(1, 15):
        r = await net.get("https://www.deviantart.com/search", params={"q": q, "page": page})
        urls = re.findall(r'(https://images-wixmp-[\w.]+/f/[^"\\ ]+?\?token=[\w.-]+)', r.text)
        best = {}
        for u in urls:
            u = html.unescape(u)
            key = u.split("/v1/")[0]
            m = re.search(r"/w_(\d+),h_(\d+)", u)
            w = int(m.group(1)) if m else 0
            if key in seen:
                continue
            if key not in best or w > best[key][0]:
                best[key] = (w, int(m.group(2)) if m else 0, u)
        if not best:
            if page == 1:
                raise _nothing("DeviantArt", r)
            return
        seen.update(best)
        yield [Candidate(url=u, source="deviantart", width=w, height=h, referer="https://www.deviantart.com/")
               for (w, h, u) in best.values() if w >= 300 or w == 0]


# ---------------------------------------------------------------- Pixiv
async def pixiv(net, q, opts):
    for p in range(1, 20):
        r = await net.get("https://www.pixiv.net/ajax/search/illustrations/" + _q(q),
                          params={"word": q, "order": "popular_d" if p == 1 else "date_d", "mode": "safe" if opts.get("safe", True) else "all",
                                  "p": p, "s_mode": "s_tag", "type": "illust_and_ugoira", "lang": "en"},
                          headers={"Referer": "https://www.pixiv.net/"})
        j = _json(r, "Pixiv")
        if j.get("error"):
            raise SourceError("Pixiv: " + str(j.get("message"))[:80])
        data = ((j.get("body") or {}).get("illust") or {}).get("data") or []
        out = []
        for d in data:
            t = d.get("url") or ""
            m = re.search(r"/img/(\d{4}/\d\d/\d\d/\d\d/\d\d/\d\d)/(\d+_p0)", t)
            if not m or d.get("xRestrict"):
                continue
            out.append(Candidate(url=f"https://i.pximg.net/img-master/img/{m.group(1)}/{m.group(2)}_master1200.jpg",
                                 source="pixiv", page=f"https://www.pixiv.net/artworks/{d.get('id')}", title=_clean(d.get("title")),
                                 width=d.get("width") or 0, height=d.get("height") or 0, referer="https://www.pixiv.net/",
                                 author=d.get("userName") or "", ai=d.get("aiType") == 2))
        if not data:
            return
        # Width/height are of the original; the master is at most 1200 px on its long side.
        for c in out:
            if c.width and c.height:
                s = min(1.0, 1200 / max(c.width, c.height))
                c.width, c.height = int(c.width * s), int(c.height * s)
        yield out


# ---------------------------------------------------------------- Imgur
async def imgur(net, q, opts):
    for page in range(0, 10):
        r = await net.get(f"https://api.imgur.com/3/gallery/search/top/all/{page}", params={"q": q},
                          headers={"Authorization": "Client-ID 546c25a59c58ad7"})
        j = _json(r, "Imgur")
        data = j.get("data") or []
        if not isinstance(data, list):
            raise SourceError("Imgur: " + str(data)[:80])
        out = []
        for d in data:
            if d.get("nsfw") and opts.get("safe", True):
                continue
            items = d.get("images") if d.get("is_album") else [d]
            for im in (items or [])[:4]:
                if (im.get("type") or "").startswith("image/") and not im.get("animated"):
                    out.append(Candidate(url=im["link"], source="imgur", page=d.get("link", ""), title=_clean(d.get("title")),
                                         width=im.get("width") or 0, height=im.get("height") or 0,
                                         preview=re.sub(r"(/\w+)\.(jpe?g|png)$", r"\1l.jpg", im["link"]) if (im.get("width") or 0) > 900 else ""))
        if not data:
            return
        yield out


# ---------------------------------------------------------------- Wallhaven
async def wallhaven(net, q, opts):
    for page in range(1, 30):
        r = await net.get("https://wallhaven.cc/api/v1/search", params={"q": q, "purity": "100", "page": page})
        j = _json(r, "Wallhaven")
        data = j.get("data") or []
        if not data:
            return
        yield [Candidate(url=d["path"], source="wallhaven", page=d.get("url", ""), width=d.get("dimension_x") or 0,
                         height=d.get("dimension_y") or 0, thumb=(d.get("thumbs") or {}).get("small", ""))
               for d in data if d.get("path")]
        if page >= (j.get("meta") or {}).get("last_page", 1):
            return


# ---------------------------------------------------------------- Wikimedia Commons
async def commons(net, q, opts):
    offset = busy = 0
    for _ in range(22):
        r = await net.get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "generator": "search", "gsrsearch": "filetype:bitmap " + q,
            "gsrnamespace": 6, "gsrlimit": 50, "gsroffset": offset, "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 3840, "iiextmetadatafilter": "LicenseShortName|Artist"},
            headers={"User-Agent": "Loupe/0.1 (personal image search app)"})
        j = _json(r, "Wikimedia")
        if j.get("error"):  # its search is often too busy for a second
            busy += 1
            if busy > 2:
                raise SourceError("Wikimedia is too busy or answers no more questions for now. Try again later.")
            await asyncio.sleep(2 * busy)
            continue
        pages = ((j.get("query") or {}).get("pages") or {}).values()
        out = []
        for p in sorted(pages, key=lambda x: x.get("index", 0)):
            ii = (p.get("imageinfo") or [{}])[0]
            if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp", "image/tiff"):
                continue
            big = ii.get("width", 0) > 3840 or ii.get("mime") == "image/tiff"
            meta = ii.get("extmetadata") or {}
            w, h = ii.get("width", 0), ii.get("height", 0)
            if big and w:
                w, h = ii.get("thumbwidth", 3840), ii.get("thumbheight", 0)
            orig = (ii.get("url") or "").split("?")[0]
            full = (ii.get("thumburl") or orig).split("?")[0] if big else orig
            pv = ""
            if w > 1000 and "/thumb/" not in orig:
                m = re.match(r"^(https://upload\.wikimedia\.org/wikipedia/[\w-]+)/([0-9a-f])/([0-9a-f]{2})/([^/?#]+)$", orig)
                if m:  # Wikimedia only makes a few widths: 330, 500, 960, 1280, 1920, 3840
                    nm = m.group(4)
                    pv = f"{m.group(1)}/thumb/{m.group(2)}/{m.group(3)}/{nm}/960px-{nm}" + ("" if nm.lower().endswith((".jpg", ".jpeg", ".png")) else ".jpg")
            out.append(Candidate(url=full, preview=pv, source="commons",
                                 page=ii.get("descriptionurl", ""), title=_clean(p.get("title", "").removeprefix("File:")),
                                 width=w, height=h,
                                 license=_clean((meta.get("LicenseShortName") or {}).get("value", "")),
                                 author=_clean((meta.get("Artist") or {}).get("value", ""), 80)))
        yield out
        cont = (j.get("continue") or {}).get("gsroffset")
        if not cont:
            return
        offset = cont


# ---------------------------------------------------------------- Openverse
async def openverse(net, q, opts):
    for page in range(1, 13):
        r = await net.get("https://api.openverse.org/v1/images/", params={"q": q, "page_size": 20, "page": page,
                                                                          "mature": "false" if opts.get("safe", True) else "true"},
                          headers={"Accept": "application/json"})
        if r.status_code in (400, 401) and page > 1:
            return
        j = _json(r, "Openverse")
        res = j.get("results") or []
        if not res:
            return
        yield [Candidate(url=d["url"], source="openverse", page=d.get("foreign_landing_url", ""), title=_clean(d.get("title")),
                         width=d.get("width") or 0, height=d.get("height") or 0,
                         license=f"{(d.get('license') or '').upper()} {d.get('license_version') or ''}".strip(),
                         author=d.get("creator") or "") for d in res if d.get("url")]
        if page >= j.get("page_count", 1):
            return


# ---------------------------------------------------------------- Pexels / Pixabay (search pages)
async def pexels(net, q, opts):
    seen = set()
    for page in range(1, 15):
        r = await net.get("https://www.pexels.com/search/" + _q(q) + "/", params={"page": page} if page > 1 else None)
        ids = re.findall(r"https://images\.pexels\.com/photos/(\d+)/([\w.-]+?\.(?:jpe?g|png))", r.text)
        out = []
        for pid, f in ids:
            if pid in seen:
                continue
            seen.add(pid)
            out.append(Candidate(url=f"https://images.pexels.com/photos/{pid}/{f}?auto=compress&cs=tinysrgb&w=3840",
                                 preview=f"https://images.pexels.com/photos/{pid}/{f}?auto=compress&cs=tinysrgb&w=500",
                                 source="pexels", page=f"https://www.pexels.com/photo/{pid}/", license="Pexels licence"))
        if not out:
            if page == 1:
                raise _nothing("Pexels", r)
            return
        yield out


async def pixabay(net, q, opts):
    seen = set()
    for page in range(1, 15):
        r = await net.get("https://pixabay.com/images/search/" + _q(q) + "/", params={"pagi": page} if page > 1 else None)
        urls = re.findall(r"https://cdn\.pixabay\.com/photo/(\d{4}/\d\d/\d\d/\d\d/\d\d/[\w-]+?)_(?:\d+|_?\w+)\.(jpg|png)", r.text)
        out = []
        for path, ext in urls:
            if path in seen:
                continue
            seen.add(path)
            out.append(Candidate(url=f"https://cdn.pixabay.com/photo/{path}_1280.{ext}", source="pixabay",
                                 preview=f"https://cdn.pixabay.com/photo/{path}_640.{ext}",
                                 referer="https://pixabay.com/", license="Pixabay licence"))
        if not out:
            if page == 1:
                raise _nothing("Pixabay", r)
            return
        yield out


# ---------------------------------------------------------------- Safebooru (anime art)
async def safebooru(net, q, opts):
    tags = " ".join(w for w in re.split(r"\s+", q.strip().lower()) if w)
    for pid in range(0, 20):
        r = await net.get("https://safebooru.org/index.php", params={"page": "dapi", "s": "post", "q": "index", "json": 1,
                                                                     "tags": tags, "limit": 100, "pid": pid})
        if not r.text.strip():
            return
        j = _json(r, "Safebooru")
        if not j:
            return
        yield [Candidate(url=d["file_url"], source="safebooru", page=f"https://safebooru.org/index.php?page=post&s=view&id={d.get('id')}",
                         width=d.get("width") or 0, height=d.get("height") or 0) for d in j if d.get("file_url")]


# ---------------------------------------------------------------- SearXNG (local, optional)
SEARX = "http://127.0.0.1:8888"


async def searxng(net, q, opts):
    for page in range(1, 10):
        try:
            r = await net.get(SEARX + "/search", tries=1, params={"q": q, "categories": "images", "format": "json", "pageno": page,
                                                                   "safesearch": 2 if opts.get("safe", True) else 0}, timeout=20)
        except Exception:
            raise SourceError("SearXNG is not running on this PC")
        res = _json(r, "SearXNG").get("results") or []
        if not res:
            return
        yield [Candidate(url=d["img_src"], source="searxng", page=d.get("url", ""), title=_clean(d.get("title")),
                         thumb=d.get("thumbnail_src") or "") for d in res if (d.get("img_src") or "").startswith("http")]


# ---------------------------------------------------------------- Any gallery URL (gallery-dl)
def _gallery_dl():
    """gallery-dl is a program of its own (GPL): beside Loupe.exe when installed, from the Python environment otherwise."""
    if INSTALLED:
        return [os.path.join(os.path.dirname(sys.executable), "gallery-dl.exe")]
    return [sys.executable, "-m", "gallery_dl"]


def signin_args(signin):
    """How gallery-dl gets the sign-in the user chose to share: from Firefox, or from a cookies.txt file."""
    if signin == "firefox":
        return ["--cookies-from-browser", "firefox"]
    return ["--cookies", signin] if signin and os.path.isfile(signin) else []


def _gallery_dl_urls(url, start, end, signin=""):
    """[(address, spare address)], and the last line of what went wrong."""
    p = subprocess.run([*_gallery_dl(), "--config-ignore", "-g", *signin_args(signin), "--range", f"{start}-{end}", "--", url], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, env={**os.environ, "PYTHONUTF8": "1"},
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = []
    for line in p.stdout.splitlines():
        u = line.strip()
        if u.startswith("| "):  # another address of the same picture
            if out and not out[-1][1] and u[2:].startswith("http"):
                out[-1] = (out[-1][0], u[2:])
        elif u.startswith("http"):
            out.append((u, ""))
    err = p.stderr.strip().splitlines()
    return out, err[-1] if err else ""


def _from_page(url, spare, title, page):
    return Candidate(url=url, source="page", page=page, title=_clean(title), referer=page, extra={"fallback": spare} if spare else {})


async def gallery(net, url, opts):
    """Everything on one page: gallery-dl for the sites it knows, otherwise the pictures in the page itself."""
    if pages.PIC.search(up.urlsplit(url).path) and not url.endswith("/"):
        try:
            async for p in pages.read(net, url, _from_page):
                yield p
            return
        except Exception:
            pass  # a site that shows a web page at an address that ends in .jpg
    start, step = 1, 100
    for _ in range(100):
        urls, err = await asyncio.to_thread(_gallery_dl_urls, url, start, start + step - 1, opts.get("signin") or "")
        if not urls:
            if start > 1:
                return
            got = 0
            try:
                async for p in pages.read(net, url, _from_page):
                    got += len(p)
                    yield p
            except Exception as e:
                if got:
                    return
                w = str(e)
                raise SourceError("That site does not let programs open this page. If you can see it signed in, see Sign-in in Settings." if re.search(r"HTTP (401|403|429)", w)
                                  else "There is no page at that address." if re.search(r"HTTP 4|unknown address", w) else f"Could not open that page ({w[:80] or type(e).__name__})")
            if not got:
                why = re.sub(r"^\[[^\]]*\]\[?\w*\]?\s*", "", err)
                raise SourceError(why[:140] if why and "nsupported" not in why else "No pictures on that page. It may need a sign-in, see Settings.")
            return
        yield [Candidate(url=u, source="page", page=url, referer=url, extra={"fallback": s} if s else {}) for u, s in urls if not pages.FILM.search(u)]
        if len(urls) < step:
            return
        start += step


# ---------------------------------------------------------------- Bluesky (public search, full-size originals)
async def bluesky(net, q, opts):
    cursor = None
    for _ in range(20):
        params = {"q": q, "limit": 100}
        if cursor:
            params["cursor"] = cursor
        r = await net.get("https://api.bsky.app/xrpc/app.bsky.feed.searchPosts", params=params)
        if r.status_code != 200 and cursor:
            return  # later pages are rate limited for anonymous use: the first pages are what it gives
        j = _json(r, "Bluesky")
        posts = j.get("posts") or []
        out = []
        for p in posts:
            if (p.get("labels") or []) and opts.get("safe", True):
                continue  # labelled posts are usually adult content
            e = p.get("embed") or {}
            imgs = e.get("images") or ((e.get("media") or {}).get("images") or [])
            handle = ((p.get("author") or {}).get("handle")) or ""
            page = f"https://bsky.app/profile/{handle}/post/{(p.get('uri') or '').split('/')[-1]}"
            for i in imgs:
                ar = i.get("aspectRatio") or {}
                if i.get("fullsize"):
                    out.append(Candidate(url=i["fullsize"], preview=i.get("thumb") or "", source="bluesky", page=page,
                                         title=_clean(i.get("alt") or (p.get("record") or {}).get("text")), author=handle,
                                         width=ar.get("width") or 0, height=ar.get("height") or 0))
        yield out
        cursor = j.get("cursor")
        if not posts or not cursor:
            return


# ---------------------------------------------------------------- ArtStation (search API, then each project's images)
async def artstation(net, q, opts):
    for page in range(1, 15):
        r = await net.get("https://www.artstation.com/api/v2/search/projects.json", params={"query": q, "page": page, "per_page": 50})
        data = _json(r, "ArtStation").get("data") or []
        if not data:
            if page == 1:
                raise _nothing("ArtStation", r)
            return
        projects = [d for d in data if not (opts.get("safe", True) and (d.get("hide_as_adult") or d.get("is_adult_content")))]

        async def one(d):
            try:
                rr = await net.get(f"https://www.artstation.com/projects/{d['hash_id']}.json", tries=1)
                return d, rr.json()
            except Exception:
                return d, None
        out = []
        for d, pj in await asyncio.gather(*[one(d) for d in projects]):
            if not pj:
                continue
            for a in (pj.get("assets") or [])[:6]:
                if a.get("has_image") and a.get("asset_type") == "image" and a.get("image_url"):
                    u = a["image_url"]
                    out.append(Candidate(url=u.replace("/large/", "/4k/") if (a.get("width") or 0) > 1920 else u,
                                         preview=u.replace("/large/", "/medium/") if "/large/" in u else "",
                                         source="artstation", page=pj.get("permalink") or d.get("url", ""), title=_clean(pj.get("title")),
                                         author=((pj.get("user") or {}).get("full_name")) or "", width=a.get("width") or 0,
                                         height=a.get("height") or 0, referer="https://www.artstation.com/",
                                         extra={"fallback": u}))
        yield out


# ---------------------------------------------------------------- Danbooru (anime art; needs a plain User-Agent)
async def danbooru(net, q, opts):
    words = [w for w in re.split(r"\s+", q.strip().lower()) if w]
    tries = ["_".join(words)] + (sorted(words, key=len, reverse=True)[:2] if len(words) > 1 else [])
    rating = "rating:general" if opts.get("safe", True) else ""
    for tag in ([tries[0]], tries[1:]) if len(tries) > 1 else ([tries[0]],):
        got = False
        for page in range(1, 15):
            r = await net.get_plain("https://danbooru.donmai.us/posts.json",
                                    params={"tags": " ".join([rating] + tag).strip(), "limit": 100, "page": page})
            j = _json(r, "Danbooru")
            if not isinstance(j, list):
                raise SourceError("Danbooru: " + str(j)[:80])
            if not j:
                break
            got = True
            yield [Candidate(url=p["file_url"], preview=p.get("large_file_url") or "", source="danbooru",
                             page=f"https://danbooru.donmai.us/posts/{p.get('id')}", width=p.get("image_width") or 0,
                             height=p.get("image_height") or 0, author=_clean(p.get("tag_string_artist"), 80),
                             title=_clean(p.get("tag_string_general"), 160), ai="ai-generated" in (p.get("tag_string_meta") or ""))
                   for p in j if p.get("file_url") and p.get("file_ext") in ("jpg", "jpeg", "png", "webp", "gif")]
        if got:
            return


# ---------------------------------------------------------------- Daum (Korean web image index, original addresses)
async def daum(net, q, opts):
    seen = set()
    for page in range(1, 10):
        r = await net.get("https://search.daum.net/search", params={"w": "img", "q": q, "page": page})
        urls = [html.unescape(u) for u in re.findall(r'(?:originalUrl|imgurl)\s*[:=]\s*"([^"]+)"', r.text)]
        out = [Candidate(url=u, source="daum") for u in dict.fromkeys(urls) if u.startswith("http") and u not in seen]
        seen.update(c.url for c in out)
        if not out:
            if page == 1:
                raise _nothing("Daum", r)
            return
        yield out


# ---------------------------------------------------------------- Mastodon (public tag timelines on three big servers)
async def mastodon(net, q, opts):
    tag = re.sub(r"[^\w]", "", q.lower().replace(" ", ""))
    words = [re.sub(r"[^\w]", "", w) for w in q.lower().split() if len(w) > 2]
    tags = list(dict.fromkeys([tag] + words))[:3]
    seen = set()
    any_ok = False
    for t in tags:
        for inst in ("mastodon.social", "mas.to", "mastodon.online"):
            max_id = None
            for _ in range(5):
                params = {"limit": 40, "only_media": "true"}
                if max_id:
                    params["max_id"] = max_id
                try:
                    r = await net.get(f"https://{inst}/api/v1/timelines/tag/{t}", params=params, tries=1)
                    sts = r.json() if r.status_code == 200 else []
                except Exception:
                    sts = []
                if not isinstance(sts, list) or not sts:
                    break
                any_ok = True
                out = []
                for st in sts:
                    if st.get("uri") in seen or (st.get("sensitive") and opts.get("safe", True)):
                        continue
                    seen.add(st.get("uri"))
                    for m in st.get("media_attachments") or []:
                        if m.get("type") == "image" and m.get("url"):
                            o = ((m.get("meta") or {}).get("original")) or {}
                            out.append(Candidate(url=m["url"], preview=m.get("preview_url") or "", source="mastodon", page=st.get("url") or "",
                                                 title=_clean(m.get("description") or st.get("content")), width=o.get("width") or 0,
                                                 height=o.get("height") or 0, author=((st.get("account") or {}).get("acct")) or ""))
                yield out
                max_id = sts[-1].get("id")
    if not any_ok:
        raise SourceError("No Mastodon posts with these words as a hashtag")


# ---------------------------------------------------------------- StockSnap (free CC0 photos)
async def stocksnap(net, q, opts):
    for page in range(1, 15):
        r = await net.get(f"https://stocksnap.io/api/search-photos/{_q(q)}/relevance/desc/{page}")
        j = _json(r, "StockSnap")
        res = j.get("results") or []
        if not res:
            if page == 1:
                raise SourceError("StockSnap gave no results")
            return
        out = []
        for p in res:
            w, h = p.get("img_width") or 0, p.get("img_height") or 0
            s = min(1.0, 960 / max(w, 1))
            out.append(Candidate(url=f"https://cdn.stocksnap.io/img-thumbs/960w/{p['img_id']}.jpg", source="stocksnap",
                                 page=f"https://stocksnap.io/photo/{p['img_id']}", width=int(w * s), height=int(h * s),
                                 title=_clean(" ".join((p.get("keywords") or [])[:8])), license="CC0"))
        yield out
        if not j.get("nextPage"):
            return


# ---------------------------------------------------------------- Art Institute of Chicago (public domain art)
async def artic(net, q, opts):
    for page in range(1, 10):
        r = await net.get("https://api.artic.edu/api/v1/artworks/search", params={
            "q": q, "limit": 100, "page": page, "fields": "id,title,image_id,is_public_domain,artist_title,thumbnail"})
        data = _json(r, "Art Institute of Chicago").get("data") or []
        out = []
        for a in data:
            if not a.get("image_id"):
                continue
            t = a.get("thumbnail") or {}
            w, h = t.get("width") or 0, t.get("height") or 0
            s = min(1.0, 843 / max(w, 1)) if w else 1  # its image server serves at most 843 px wide, with its own Referer
            out.append(Candidate(url=f"https://www.artic.edu/iiif/2/{a['image_id']}/full/843,/0/default.jpg",
                                 preview=f"https://www.artic.edu/iiif/2/{a['image_id']}/full/400,/0/default.jpg",
                                 referer="https://www.artic.edu/",
                                 source="artic", page=f"https://www.artic.edu/artworks/{a['id']}", title=_clean(a.get("title")),
                                 author=_clean(a.get("artist_title"), 80), width=int(w * s), height=int(h * s),
                                 license="Public domain" if a.get("is_public_domain") else "Rights reserved (Art Institute of Chicago)"))
        if not data:
            if page == 1:
                raise SourceError("The Art Institute of Chicago has nothing for these words")
            return
        yield out


# ---------------------------------------------------------------- Reddit communities (through the Arctic Shift archive)
def reddit_source(sub):
    sub = re.sub(r"^(https?://)?(www\.|old\.)?(reddit\.com/)?/?r/", "", sub.strip()).strip("/ ").split("/")[0]

    async def gen(net, q, opts):
        before = None
        any_ok = False
        for _ in range(20):
            params = {"subreddit": sub, "limit": 100}
            if q:
                params["title"] = q
            if before:
                params["before"] = before
            r = await net.get("https://arctic-shift.photon-reddit.com/api/posts/search", params=params, timeout=40)
            j = _json(r, "Reddit archive")
            data = j.get("data") or []
            if r.status_code != 200 and not any_ok:
                raise SourceError(f"Reddit archive: {str(j.get('error') or r.status_code)[:80]}")
            if not data:
                if not any_ok and q:  # no title match: take the community's latest image posts, the judge sorts them
                    q = ""
                    continue
                return
            any_ok = True
            out = []
            for p in data:
                if p.get("over_18") and opts.get("safe", True):
                    continue
                page = "https://www.reddit.com" + (p.get("permalink") or "")
                u = p.get("url") or ""
                if re.search(r"^https://(i\.redd\.it|i\.imgur\.com)/\w+\.(jpe?g|png|webp|gif)$", u):
                    out.append(Candidate(url=u, source="reddit", page=page, title=_clean(p.get("title")), author=p.get("author") or ""))
                for m in (p.get("media_metadata") or {}).values():
                    src = ((m or {}).get("s") or {})
                    if src.get("u"):
                        out.append(Candidate(url=html.unescape(src["u"]), source="reddit", page=page, title=_clean(p.get("title")),
                                             width=src.get("x") or 0, height=src.get("y") or 0, author=p.get("author") or ""))
            yield out
            before = min(int(p.get("created_utc") or 0) for p in data) or None
            if not before:
                return
    return sub, gen


# ---------------------------------------------------------------- More like an example image (Yandex similar images)
def similar_source(image_url):
    async def gen(net, q, opts):
        got = False
        for page in range(0, 3):
            params = {"rpt": "imageview", "url": image_url, "cbir_page": "similar"}
            if page:
                params["p"] = page
            r = await net.get("https://yandex.com/images/search", params=params)
            if "captcha" in str(r.url):
                if not got:
                    raise SourceError("Yandex asked for a captcha")
                return
            t = html.unescape(r.text)
            urls = [u.replace("\\/", "/") for u in dict.fromkeys(re.findall(r'"origUrl":"([^"]+)"', t))]
            if not urls:
                if not got:
                    raise SourceError("Yandex found no similar images for this example")
                return
            got = True
            yield [Candidate(url=u, source="similar") for u in urls]
    return gen


# ---------------------------------------------------------------- image boards (Danbooru, Moebooru and Gelbooru engines)
# Thousands of art and anime boards run one of three open engines with the same public API,
# so one reader per engine covers them all.
BOARD_ENGINES = ("danbooru", "moebooru", "gelbooru")
BOARD_SAFE = {"danbooru": "rating:general", "moebooru": "rating:s", "gelbooru": "-rating:explicit -rating:questionable"}
BOARD_EXT = ("jpg", "jpeg", "png", "webp", "gif")


def board_request(engine, base, tags, page, limit=100):
    """The address and query for one page of a board's API."""
    if engine == "danbooru":
        return f"{base}/posts.json", {"tags": tags, "limit": limit, "page": page}
    if engine == "moebooru":
        return f"{base}/post.json", {"tags": tags, "limit": limit, "page": page}
    return f"{base}/index.php", {"page": "dapi", "s": "post", "q": "index", "json": 1, "tags": tags, "limit": limit, "pid": page - 1}


def board_rows(j):
    if isinstance(j, dict):
        j = j.get("post") or j.get("posts") or []
    return j if isinstance(j, list) else None


def board_engine_of(rows):
    """Which engine answered, from the fields of its first post (None if it is not a board)."""
    if not rows or not isinstance(rows[0], dict):
        return None
    d = rows[0]
    if "image_width" in d and "file_ext" in d:
        return "danbooru"
    if "jpeg_url" in d or ("sample_url" in d and "author" in d and "width" in d):
        return "moebooru"
    if "directory" in d or ("preview_url" in d and "owner" in d):
        return "gelbooru"
    return None


def board_candidate(engine, base, key, d):
    if not isinstance(d, dict):
        return None
    if engine == "danbooru":
        url, prev = d.get("file_url"), d.get("large_file_url")
        w, h, page = d.get("image_width"), d.get("image_height"), f"{base}/posts/{d.get('id')}"
        author, tags, meta = d.get("tag_string_artist"), d.get("tag_string_general"), d.get("tag_string_meta") or ""
    elif engine == "moebooru":
        url, prev = d.get("file_url"), d.get("sample_url")
        w, h, page = d.get("width"), d.get("height"), f"{base}/post/show/{d.get('id')}"
        author, tags, meta = d.get("author"), d.get("tags"), ""
    else:
        url = d.get("file_url") or (f"{base}/images/{d['directory']}/{d['image']}" if d.get("directory") and d.get("image") else "")
        prev = d.get("sample_url") if d.get("sample") else ""
        w, h, page = d.get("width"), d.get("height"), f"{base}/index.php?page=post&s=view&id={d.get('id')}"
        author, tags, meta = d.get("owner"), d.get("tags"), ""
    if not url or not isinstance(url, str):
        return None
    url = ("https:" + url) if url.startswith("//") else url
    prev = (("https:" + prev) if isinstance(prev, str) and prev.startswith("//") else prev) or ""
    if url.rsplit(".", 1)[-1].split("?")[0].lower() not in BOARD_EXT or not url.startswith(("http://", "https://")):
        return None
    tags = " ".join(tags) if isinstance(tags, list) else str(tags or "")
    ai = "ai-generated" in meta or "ai-generated" in tags or "ai_generated" in tags
    try:
        w, h = int(w or 0), int(h or 0)
    except (TypeError, ValueError):
        w = h = 0
    return Candidate(url=url, preview=prev if prev != url else "", source=key, page=page, width=w, height=h,
                     author=_clean(author, 80), title=_clean(tags, 160), ai=ai)


def board_tag_tries(q):
    words = [w for w in re.split(r"\s+", q.strip().lower()) if w]
    if not words:
        return [""]
    tries = ["_".join(words)]
    if len(words) > 1:
        tries += sorted(words, key=len, reverse=True)[:2]
    return tries


def board_reader(base, key, label, trusted, engine=None, pages=15):
    """A source for one board. trusted: a fixed built-in host; otherwise every request is checked and pinned."""
    base = base.rstrip("/")

    async def get(net, url, params):
        full = url + "?" + up.urlencode(params)
        if trusted:
            r = await net.get_plain(full)
            if r.status_code != 200:
                raise SourceError(f"{label} answered HTTP {r.status_code}")
            return _json(r, label) if r.text.strip() else []
        j = await net.get_json_checked(full)
        return [] if j is None else j

    async def gen(net, q, opts):
        eng = engine
        if eng is None:  # find out which engine the board runs
            for cand in BOARD_ENGINES:
                url, params = board_request(cand, base, "", 1, 2)
                try:
                    rows = board_rows(await get(net, url, params))
                except Exception:
                    continue
                if board_engine_of(rows) == cand:
                    eng = cand
                    break
            if eng is None:
                raise SourceError(f"{label} is not a board Loupe can read (Danbooru, Moebooru or Gelbooru engine), or it asks for an account")
        safe = BOARD_SAFE[eng] if opts.get("safe", True) else ""
        for tag in board_tag_tries(q):
            got = False
            for page in range(1, pages + 1):
                url, params = board_request(eng, base, " ".join(x for x in (safe, tag) if x), page)
                rows = board_rows(await get(net, url, params))
                if rows is None:
                    raise SourceError(f"{label} sent something that is not a list of posts")
                if not rows:
                    break
                got = True
                out = [c for c in (board_candidate(eng, base, key, d) for d in rows) if c]
                if out:
                    yield out
            if got:
                return
    return gen


def board_source(domain):
    """Any image board the user names, by domain."""
    domain = re.sub(r"^https?://", "", domain.strip().lower()).split("/")[0].removeprefix("www.")
    return domain, board_reader("https://" + domain, "board:" + domain, domain, trusted=False)


# ---------------------------------------------------------------- registry
SOURCES = {
    # key: (label, group, default on, function)
    "pinterest": ("Pinterest", "Social and art", True, pinterest),
    "tumblr": ("Tumblr", "Social and art", True, tumblr),
    "deviantart": ("DeviantArt", "Social and art", True, deviantart),
    "pixiv": ("Pixiv", "Social and art", False, pixiv),
    "imgur": ("Imgur", "Social and art", True, imgur),
    "flickr": ("Flickr", "Social and art", True, flickr),
    "bing": ("Bing Images", "Whole web", True, bing),
    "yandex": ("Yandex Images", "Whole web", True, yandex),
    "brave": ("Brave Images", "Whole web", True, brave),
    "searxng": ("SearXNG (this PC)", "Whole web", False, searxng),
    "wallhaven": ("Wallhaven", "Free photos and wallpapers", True, wallhaven),
    "pexels": ("Pexels", "Free photos and wallpapers", True, pexels),
    "pixabay": ("Pixabay", "Free photos and wallpapers", True, pixabay),
    "commons": ("Wikimedia Commons", "Free photos and wallpapers", True, commons),
    "openverse": ("Openverse", "Free photos and wallpapers", True, openverse),
    "safebooru": ("Safebooru (anime)", "Anime", False, safebooru),
    "bluesky": ("Bluesky", "Social and art", True, bluesky),
    "artstation": ("ArtStation", "Social and art", True, artstation),
    "mastodon": ("Mastodon", "Social and art", False, mastodon),
    "daum": ("Daum (Korean web)", "Whole web", True, daum),
    "stocksnap": ("StockSnap", "Free photos and wallpapers", True, stocksnap),
    "artic": ("Art Institute of Chicago", "Museums", False, artic),
    "danbooru": ("Danbooru (anime)", "Anime", False, danbooru),
    "yandere": ("Yande.re (anime, high resolution)", "Anime", False,
                board_reader("https://yande.re", "yandere", "Yande.re", trusted=True, engine="moebooru")),
    "konachan": ("Konachan (anime wallpapers)", "Anime", False,
                 board_reader("https://konachan.net", "konachan", "Konachan", trusted=True, engine="moebooru")),
}

# Sources whose images carry a free-to-use licence (used by the "free to use only" mode)
FREE = {"commons", "openverse", "pexels", "pixabay", "stocksnap", "artic"}


def site_source(domain):
    """Search one website through Bing and Yandex with site:."""
    domain = re.sub(r"^https?://", "", domain.strip().lower()).split("/")[0]

    async def gen(net, q, opts):
        sq = f"site:{domain} {q}"
        got = False
        for fn in (bing, yandex):
            try:
                async for page in fn(net, sq, opts, name="site:" + domain):
                    got = True
                    yield page
            except SourceError:
                continue
        if not got:
            raise SourceError(f"No results on {domain}")
    return domain, gen


def preview_keys():
    """Fast sources for the examples preview."""
    return ["pinterest", "bing", "wallhaven", "deviantart"]
