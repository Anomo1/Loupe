"""The pictures of any web page: for the sites gallery-dl does not know. Also single picture addresses and typed lists of them."""
import asyncio
import html
import json
import re
import urllib.parse as up
from html.parser import HTMLParser

from .net import MAX_BYTES

PAGE = 8 << 20  # no honest page is larger than this
PIC = re.compile(r"\.(jpe?g|png|webp|gif|avif|bmp|tiff?)(?=$|[?#&:!/@])", re.I)
FILM = re.compile(r"\.(mp4|webm|m4v|mov|mkv|m3u8|mp3|zip|pdf)(?=$|[?#])", re.I)
LAZY = ("data-full", "data-full-url", "data-original", "data-orig-file", "data-large_image", "data-large-file", "data-zoom-image", "data-hi-res-src",
        "data-highres", "data-image", "data-lazy-src", "data-src", "data-url", "data-img")
SETS = ("data-srcset", "data-lazy-srcset", "srcset")
IN_CODE = re.compile(r"https?:(?:\\?/|\\u002f){2}(?:[^\s\"'<>\\()]|\\/|\\u002[6f])+", re.I)


def biggest(srcset):
    """The largest entry of a srcset list ("a.jpg 640w, b.jpg 2x")."""
    best, top = "", -1.0
    for part in re.split(r",\s+|,(?=https?:|/)", srcset or ""):
        bits = part.split()
        if not bits:
            continue
        size = 1.0
        if len(bits) > 1:
            m = re.fullmatch(r"([\d.]+)[wx]", bits[-1])
            size = float(m.group(1)) if m else 1.0
        if size > top:
            best, top = bits[0].strip(","), size
    return best


class Reader(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.found, self.seen = base, [], set()
        self.link, self.title, self.next, self.in_title, self.code, self.in_code = "", "", "", False, [], False

    def full(self, u):
        u = html.unescape((u or "").strip())
        if not u or u.startswith(("data:", "blob:", "javascript:", "about:", "#")):
            return ""
        try:
            u = up.urljoin(self.base, u).split("#")[0]
        except ValueError:
            return ""
        return u.replace(" ", "%20") if u.startswith(("http://", "https://")) else ""

    def add(self, main, spare="", title="", w=0, h=0):
        main, spare = self.full(main), self.full(spare)
        if not main:
            main, spare = spare, ""
        if main and main not in self.seen and len(self.found) < 20000 and not FILM.search(main):
            self.seen.add(main)
            if spare:
                self.seen.add(spare)
            self.found.append({"url": main, "spare": spare if spare != main else "", "title": re.sub(r"\s+", " ", title or "").strip()[:200]})

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "base" and a.get("href"):
            self.base = self.full(a["href"]) or self.base
        elif tag == "title":
            self.in_title = True
        elif tag == "script":
            self.in_code = True
        elif tag in ("a", "link") and "next" in a.get("rel", "").lower().split():
            self.next = self.next or self.full(a.get("href"))
        if tag == "a":
            self.link = a.get("href", "") if PIC.search(a.get("href", "")) else ""
            if self.link:
                self.add(self.link, title=a.get("title", ""))
        elif tag == "meta" and a.get("property", a.get("name", "")).lower() in ("og:image", "og:image:url", "twitter:image", "twitter:image:src"):
            self.add(a.get("content"))
        elif tag == "link" and a.get("rel", "").lower() == "image_src":
            self.add(a.get("href"))
        elif tag in ("img", "source", "amp-img"):
            if tag == "source" and not a.get("type", "image/").startswith("image/"):
                return
            if self.link:  # the picture behind the small one is already in the list
                self.seen.add(self.full(a.get("src")))
                return
            lazy = next((a[k] for k in LAZY if a.get(k) and not a[k].lstrip().startswith(("{", "["))), "")
            many = next((biggest(a[k]) for k in SETS if a.get(k)), "")
            self.add(lazy if lazy and lazy != a.get("src") and not many else many or lazy or a.get("src"), a.get("src", ""), a.get("alt") or a.get("title", ""))
        for m in re.findall(r"url\(\s*['\"]?([^'\")]+)", a.get("style", "")):
            self.add(m)

    def handle_endtag(self, tag):
        if tag == "a":
            self.link = ""
        elif tag == "title":
            self.in_title = False
        elif tag == "script":
            self.in_code = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif self.in_code and len(data) < 3_000_000:
            self.code.append(data)


def pictures(text, base):
    """(list of pictures, title, address of the next page). Sites that build their page with scripts keep the addresses in the script."""
    r = Reader(base)
    try:
        r.feed(text)
        r.close()
    except (ValueError, AssertionError):
        pass
    for code in r.code:
        for m in IN_CODE.findall(code):
            m = re.sub(r"\\u002f", "/", m, flags=re.I).replace("\\/", "/").replace("\\u0026", "&")
            if PIC.search(m.split("?")[0]):
                r.add(m)
    return r.found, re.sub(r"\s+", " ", r.title).strip()[:200], r.next


def charset(head, ctype):
    m = re.search(r"charset=([\w-]+)", ctype) or re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", head[:3000], re.I)
    v = m.group(1) if m else "utf-8"
    return v.decode() if isinstance(v, bytes) else v


async def read(net, url, make):
    """Yields lists of candidates from the page and the pages after it. make(url, spare, title, page) builds one."""
    been = set()
    for _ in range(30):
        if not url or url in been:
            return
        been.add(url)
        where = []
        body, ctype = await net.fetch_image(url, None, accept="text/html,application/xhtml+xml,image/*;q=0.9,*/*;q=0.8", landed=where, max_bytes=PAGE if not PIC.search(url.split("?")[0]) else MAX_BYTES)
        here = where[-1] if where else url
        if ctype.startswith("image/") or (not ctype.startswith("text/") and PIC.search(url.split("?")[0])):
            yield [make(here, "", "", url)]
            return
        try:
            text = body.decode(charset(body, ctype), "replace")
        except LookupError:
            text = body.decode("utf-8", "replace")
        if "json" in ctype:
            try:
                text = json.dumps(json.loads(text), ensure_ascii=False)
            except ValueError:
                pass
            text = "<script>" + text.replace("</", "<\\/") + "</script>"
        found, title, nxt = await asyncio.to_thread(pictures, text, here)
        yield [make(f["url"], f["spare"], f["title"] or title, here) for f in found]
        url = nxt if nxt and up.urlsplit(nxt).hostname == up.urlsplit(here).hostname else ""
