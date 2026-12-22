"""Run controller: finds exactly N good, unique images for a query.

Flow per candidate: pre-filter (link seen, blocked, known size) -> download -> decode -> filters ->
exact and near duplicates (this run, history, PC) -> CLIP relevance -> look-alike check -> save.
Every candidate ends in exactly one ledger bucket.
"""
import asyncio
import json
import math
import os
import random
import re
import shutil
import threading
import time
import urllib.parse as up
from collections import Counter, deque
from pathlib import Path

import numpy as np
from PIL import ImageOps

from . import imaging
from . import sources as S
from .english import english
from .ai import Judge, aesthetic, load_aesthetic
from . import ai
from .net import Net, Refused, TooBig, host_of
from .store import DATA, MODEL_DIR
from .tokens import Tokens

BUCKETS = {
    "saved": "Saved",
    "dup_link": "Same link seen already",
    "dup_exact": "Exact copy in this run",
    "dup_near": "Near copy in this run",
    "dup_similar": "Same picture, edited, in this run",
    "dup_history": "Already found in an earlier run",
    "dup_pc": "Already on your PC",
    "too_small": "Too small",
    "filtered": "Did not match your filters",
    "off_topic": "Off topic",
    "unlike_example": "Like your 'not this' examples",
    "without_word": "Showed a 'without' word",
    "failed_download": "Download failed",
    "not_image": "Not an image",
    "blocked": "Blocked site",
    "ranked_out": "Lower score than the kept ones (Best mode)",
    "save_failed": "Could not be saved to the folder",
    "no_licence": "No free-to-use licence",
    "watermarked": "Looked watermarked (stock preview)",
    "video": "A video, not an image",
}
NEAR = {"loose": 4, "normal": 6, "strict": 10}
_MANIFEST_LOCK = threading.Lock()
TYPES = ["jpg", "png", "webp", "gif", "avif", "bmp", "tif"]
SIZE_PARAMS = {"w", "h", "width", "height", "auto", "fit", "crop", "q", "quality", "fm", "format", "cs", "dpr", "s",
               "size", "resize", "dl", "ixlib", "ixid", "fp-x", "fp-y", "fp-z", "rect", "sz", "scale"}
AI_WORDS = re.compile(r"\b(ai[- ]?generated|ai[- ]?art|ai[- ]?made|midjourney|stable ?diffusion|dall[- ]?e|novelai|sdxl|#ai)\b", re.I)
_DECODE = threading.BoundedSemaphore(4)  # big images take a lot of memory while decoding
VIDEO = re.compile(r"\.(mp4|webm|m4v|mov|mkv|m3u8|mp3|m4a)$", re.I)
LOW = 25        # refill a source buffer below this many candidates
BATCH = 16
WATCH_EVERY = 24 * 3600
MOST = 10000
WEB = re.compile(r"^(https?://|www\.)[^\s/]+\.[^\s/]+\S*$", re.I)
# These describe their pictures in English, so a search in another language finds far more with the translation.
ENGLISH_SITES = {"deviantart", "flickr", "openverse", "commons", "pexels", "stocksnap", "wallhaven", "artstation", "artic", "danbooru", "safebooru", "yandere",
                 "konachan", "imgur", "bluesky", "mastodon"}
LOW_DISK = 600 * 1024 * 1024  # stop saving below this much free space on the target drive


def url_key(url):
    """Same image at another size or with other resize parameters gets the same key."""
    try:
        p = up.urlsplit(url)
    except ValueError:
        return url
    host = (p.hostname or "").lower().removeprefix("www.")
    path = p.path
    if host.endswith("pinimg.com"):
        path = re.sub(r"^/(originals|\d+x(\d+)?(_RS)?)/", "/", path)
    elif "wixmp" in host:
        path = path.split("/v1/")[0]
    elif host.endswith("media.tumblr.com"):
        path = re.sub(r"/s\d+x\d+/", "/", path)
    elif host.endswith("staticflickr.com"):
        path = re.sub(r"_[a-z]\.(jpg|png)$", r".\1", path)
    elif host in ("upload.wikimedia.org", "thumb.wikimedia.org"):
        host = "upload.wikimedia.org"
        if "/thumb/" in path:
            path = path.replace("/thumb/", "/").rsplit("/", 1)[0]
    elif host == "cdn.pixabay.com":
        path = re.sub(r"_(\d+|_?\w+)\.(jpg|png)$", "", path)
    elif host == "i.pximg.net":
        m = re.search(r"/(\d+)_p(\d+)", path)
        path = f"/{m.group(1)}_p{m.group(2)}" if m else path
    q = [(k, v) for k, v in up.parse_qsl(p.query, keep_blank_values=True) if k.lower() not in SIZE_PARAMS and not k.lower().startswith("utm_")]
    if "wixmp" in host or host in ("images.pexels.com", "i.pinimg.com"):
        q = []
    return host + path + ("?" + up.urlencode(sorted(q)) if q else "")


def wikimedia_thumb(url, width=3840):
    """The server-made smaller copy of a Wikimedia original, or None for other addresses."""
    m = re.match(r"^https://upload\.wikimedia\.org/wikipedia/([\w-]+)/([0-9a-f])/([0-9a-f]{2})/([^/?#]+)(?:\?.*)?$", url)
    if not m:
        return None
    proj, a, ab, name = m.groups()
    ext = "" if name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) else ".jpg"
    return f"https://upload.wikimedia.org/wikipedia/{proj}/thumb/{a}/{ab}/{name}/{width}px-{name}{ext}"


_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


def glob_escape(s):
    return re.sub(r"([\[\]*?])", r"[\1]", s)


def safe_name(s, n=80):
    s = _BAD.sub(" ", str(s or "")).strip()
    s = re.sub(r"\s+", " ", s)[:n].rstrip(". ")
    if not s or s.lower().split(".")[0] in _RESERVED:
        s = "images" if not s else "_" + s
    return s


def clean_opts(o, settings):
    """Validates a run request from the UI. Raises ValueError with a sentence for the user."""
    o = dict(o or {})
    q = re.sub(r"\s+", " ", str(o.get("query") or "")).strip()[:200]
    without = [re.sub(r"\s+", " ", str(w)).strip()[:60] for w in (o.get("without") or [])][:20]
    without = [w for w in without if w]
    typed = q.split(" ") if q else []
    if typed and all(WEB.match(x) for x in typed):  # a web address instead of words: take the pictures of that page
        o["pages"] = [x if x.lower().startswith("http") else "https://" + x for x in typed] + list(o.get("pages") or [])
        o["sources"], o["sites"], o["subs"], o["boards"], o["free_only"], q = [], [], [], [], False, ""
    if o.get("all"):
        o["target"] = MOST
    try:
        target = int(o["target"]) if o.get("target") not in (None, "") else 50
    except (TypeError, ValueError):
        raise ValueError("The number of images must be a whole number.")
    if not 1 <= target <= 10000:
        raise ValueError("Ask for between 1 and 10,000 images.")
    keys = o.get("sources")
    if keys is None and o.get("all"):
        keys = []
    if keys is None:
        keys = settings.get("sources") or [k for k, v in S.SOURCES.items() if v[2]]
    keys = [k for k in keys if k in S.SOURCES]
    sites = []
    for d in (o.get("sites") or [])[:20]:
        d = re.sub(r"^https?://", "", str(d).strip().lower()).split("/")[0].removeprefix("www.")
        if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", d):
            sites.append(d)
    pages = []
    for u in (o.get("pages") or [])[:10]:
        u = str(u).strip()
        if re.match(r"^https?://[^\s/]+\.[^\s/]+", u):
            pages.append(u)
    boards = []
    for d in (o.get("boards") or [])[:10]:
        d = re.sub(r"^https?://", "", str(d).strip().lower()).split("/")[0].removeprefix("www.")
        if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", d) and not re.fullmatch(r"[0-9.]+", d) and d not in boards:
            boards.append(d)
    subs = []
    for x in (o.get("subs") or [])[:20]:
        x = re.sub(r"^(https?://)?(www\.|old\.)?(reddit\.com/)?/?r/", "", str(x).strip()).strip("/ ").split("/")[0]
        if re.fullmatch(r"\w{2,30}", x) and x.lower() not in [y.lower() for y in subs]:
            subs.append(x)
    free_only = bool(o.get("free_only", False))
    if free_only:  # only sources whose images carry a free-to-use licence
        keys = [k for k in keys if k in S.FREE] or sorted(S.FREE)
        sites, pages, subs, boards = [], [], [], []
    if not keys and not sites and not pages and not subs and not boards:
        raise ValueError("Turn on at least one source, site or page.")
    pos = [int(x) for x in (o.get("pos") or [])[:50] if str(x).isdigit()]
    neg = [int(x) for x in (o.get("neg") or [])[:50] if str(x).isdigit()]
    if not q and not pages and not pos:
        raise ValueError("Type what you are looking for.")

    def num(k, d, lo, hi):
        try:
            return max(lo, min(hi, int(o.get(k, d))))
        except (TypeError, ValueError):
            return d
    types = [t for t in (o.get("types") or TYPES) if t in TYPES] or TYPES
    return {
        "all": bool(o.get("all") and pages and not q and not keys and not sites and not subs and not boards), "signin": str(settings.get("signin") or ""),
        "query": q, "without": without, "target": target, "sources": keys, "sites": sites, "pages": pages,
        "min_w": num("min_w", 500, 0, 20000), "min_h": num("min_h", 500, 0, 20000),
        "orientation": o.get("orientation") if o.get("orientation") in ("any", "landscape", "portrait", "square") else "any",
        "types": types, "animated": bool(o.get("animated", True)), "skip_ai": bool(o.get("skip_ai", True)),
        "mode": "best" if o.get("mode") == "best" else "fast",
        "strictness": o.get("strictness") if o.get("strictness") in ("loose", "normal", "strict") else "normal",
        "pos": pos, "neg": neg, "safe": bool(settings.get("safe", True)), "subs": subs, "boards": boards, "free_only": free_only,
        "similar": bool(o.get("similar", True)), "skip_wm": bool(o.get("skip_wm", True)),
        "watch": bool(o.get("watch", False)), "watch_n": num("watch_n", 25, 1, 1000),
    }


def orientation_ok(w, h, want):
    if want == "any" or not w or not h:
        return True
    r = w / h
    return {"landscape": r > 1.1, "portrait": r < 0.9, "square": 0.9 <= r <= 1.1}[want]


class Batcher:
    """Collects images from many workers and embeds them on the GPU in batches."""

    def __init__(self, clip):
        self.clip = clip
        self.items = []
        self.timer = None

    async def embed(self, img):
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        self.items.append((img, fut))
        if len(self.items) >= BATCH:
            self._kick()
        elif self.timer is None:
            self.timer = loop.call_later(0.15, self._kick)
        return await fut

    def _kick(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        items, self.items = self.items[:BATCH], self.items[BATCH:]
        if items:
            asyncio.ensure_future(self._run(items))
        if self.items:
            self.timer = asyncio.get_running_loop().call_later(0.05, self._kick)

    async def _run(self, items):
        try:
            embs = await asyncio.to_thread(self.clip.image_emb, [i for i, _ in items])
            for (_, fut), e in zip(items, embs):
                if not fut.done():
                    fut.set_result(e)
        except Exception as e:
            for _, fut in items:
                if not fut.done():
                    fut.set_exception(e)


def label_of(opts):
    """What a search is called in the list: its words, or where its pages are."""
    if opts.get("query"):
        return opts["query"]
    pages = opts.get("pages") or []
    if not pages:
        return "Look-alikes of my examples" if opts.get("pos") else "Images"
    p = up.urlsplit(pages[0])
    name = (p.hostname or "").removeprefix("www.") + up.unquote(p.path).rstrip("/")
    return name[:80] + (f" (+{len(pages) - 1})" if len(pages) > 1 else "")


class Feed:
    def __init__(self, key, label, factory):
        self.key, self.label, self.factory = key, label, factory
        self.gen = None
        self.buf = deque()
        self.status, self.error = "waiting", ""
        self.found = self.pages = self.taken = self.saved = 0
        self.ended = False      # the source has no more pages (or failed)
        self.stale = 0          # pages in a row that brought no new link
        self.replay = 0         # pages to fetch again after a restart before staleness counts
        self.fetching = False
        self.task = None
        self.want = asyncio.Event()

    def weight(self):
        return (self.saved + 1) / (self.taken + 4) + 0.03

    def view(self):
        return {"key": self.key, "label": self.label, "status": self.status, "error": self.error, "found": self.found,
                "pages": self.pages, "tried": self.taken, "saved": self.saved}


class Run:
    def __init__(self, eng, rid, opts, folder):
        self.eng, self.id, self.opts, self.folder = eng, rid, opts, Path(folder)
        self.target = opts["target"]
        self.ledger = Counter()
        self.feeds = {}
        self.state, self.message = "starting", ""
        self.pause_ev = asyncio.Event()
        self.pause_ev.set()
        self.supply_ev = asyncio.Event()
        self.lock = asyncio.Lock()
        self.stopping = False
        self.staged = []
        self.saving = set()
        self.finishing = False
        self.abort = False
        self.task = None
        self.workers = []
        self.judge = None
        self.relevance = "waiting"
        self.started = time.time()
        own = eng.store.run_sets(rid)
        self.saved = len(eng.store.images(rid))
        self.r_shas = set(own["shas"])
        self.r_hashes = list(int(h) for h in own["hashes"])
        self.r_embs = list(own["embs"]) if own["embs"] is not None else []
        self.r_ukeys = set(own["ukeys"])
        self.hist = eng.store.history(rid)
        self.near = NEAR.get(eng.store.settings().get("near_dup"), 6)
        self.blocked = [b.lower() for b in eng.store.settings().get("blocked") or []]
        self._dirty = True
        self._last_save = 0
        self.english = ""       # the words in English, for the matching model
        self.unchecked = False  # the user did not want to wait for the matching model

    # ------------------------------------------------------------ view and events
    def view(self):
        return {"id": self.id, "query": self.opts["query"], "state": self.state, "message": self.message,
                "target": self.target, "saved": self.saved, "staged": len(self.staged), "mode": self.opts["mode"],
                "ledger": dict(self.ledger), "sources": [f.view() for f in self.feeds.values()],
                "relevance": self.relevance, "folder": str(self.folder), "seconds": round(time.time() - self.started), "label": label_of(self.opts),
                "english": self.english, "all": bool(self.opts.get("all"))}

    def changed(self):
        self._dirty = True

    async def _ticker(self):
        while True:
            await asyncio.sleep(0.3)
            self._flush()

    def _flush(self, force=False):
        if self._dirty or force:
            self._dirty = False
            v = self.view()
            self.eng.emit("run", v)
            if force or time.time() - self._last_save > 2:
                self._last_save = time.time()
                self.eng.store.update_run(self.id, state=self.state, ledger=v["ledger"], target=self.target,
                                          sources={f["key"]: f for f in v["sources"]})

    def count(self, bucket):
        self.ledger[bucket] += 1
        self.changed()

    # ------------------------------------------------------------ supply
    def _make_feeds(self):
        o, net = self.opts, self.eng.net
        sopts = {"safe": o["safe"], "signin": o.get("signin") or ""}
        en = self.english or o["query"]
        for k in o["sources"]:
            if k not in self.feeds:
                label, _, _, fn = S.SOURCES[k]
                self.feeds[k] = Feed(k, label, lambda fn=fn, w=en if k in ENGLISH_SITES else o["query"]: fn(net, w, sopts))
        for d in o["sites"]:
            key = "site:" + d
            if key not in self.feeds:
                _, fn = S.site_source(d)
                self.feeds[key] = Feed(key, d, lambda fn=fn: fn(net, o["query"], sopts))
        for u in o["pages"]:
            key = "page:" + u
            if key not in self.feeds:
                self.feeds[key] = Feed(key, host_of(u) or u, lambda u=u: self._page_gen(u, sopts))
        for d in o.get("boards") or []:
            key = "board:" + d
            if key not in self.feeds:
                _, fn = S.board_source(d)
                self.feeds[key] = Feed(key, d, lambda fn=fn: fn(net, en, sopts))
        for sub in o.get("subs") or []:
            key = "reddit:" + sub.lower()
            if key not in self.feeds:
                _, fn = S.reddit_source(sub)
                self.feeds[key] = Feed(key, "r/" + sub, lambda fn=fn: fn(net, o["query"], sopts))
        if o.get("similar", True) and not o.get("free_only"):
            # every liked example that has a web address also brings images that look like it
            for rid in o["pos"][:6]:
                key = f"similar:{rid}"
                r = self.eng.store.q("select url from refs where id=?", (rid,))
                url = (r[0]["url"] if r else "") or ""
                if key not in self.feeds and url.startswith("http"):
                    self.feeds[key] = Feed(key, f"Look-alikes of example {len([k for k in self.feeds if k.startswith('similar:')]) + 1}",
                                           lambda url=url: S.similar_source(url)(net, o["query"], sopts))

    async def _page_gen(self, url, sopts):
        await self.eng.net.check(url)
        async for page in S.gallery(self.eng.net, url, sopts):
            yield page

    def prefilter(self, c):
        """Free checks before any download. Returns True to keep the candidate."""
        k = url_key(c.url)
        if k in self.r_ukeys:
            return self.count("dup_link")
        self.r_ukeys.add(k)
        c.extra["ukey"] = k
        if k in self.hist["ukeys"]:
            return self.count("dup_history")
        h = host_of(c.url)
        if any(h == b or h.endswith("." + b) for b in self.blocked):
            return self.count("blocked")
        if VIDEO.search(up.urlsplit(c.url).path):
            return self.count("video")
        o = self.opts
        if c.width and c.height:
            if c.width < o["min_w"] or c.height < o["min_h"]:
                return self.count("too_small")
            if not orientation_ok(c.width, c.height, o["orientation"]):
                return self.count("filtered")
        if o.get("free_only") and not c.license:
            return self.count("no_licence")
        title = (c.title or "").lower()
        if o["skip_ai"] and (c.ai or AI_WORDS.search(title)):
            return self.count("filtered")
        if title and any(re.search(r"\b" + re.escape(w.lower()) + r"\b", title) for w in o["without"]):
            return self.count("without_word")
        return True

    async def _pager(self, f):
        try:
            while not self.stopping:
                await f.want.wait()
                f.want.clear()
                await self.pause_ev.wait()
                if len(f.buf) >= LOW:
                    continue
                if f.gen is None:
                    f.gen = f.factory()
                    f.replay = f.pages  # pages it already sent once: their links are known, not a sign of a stuck site
                f.status = "searching" if not f.pages else f.status
                self.changed()
                f.fetching = True
                try:
                    page = await asyncio.wait_for(f.gen.__anext__(), 120)
                except StopAsyncIteration:
                    f.ended = True
                    f.status = "done" if f.pages else "empty"
                    if not f.pages:
                        f.error = "No results for these words"
                    break
                finally:
                    f.fetching = False
                f.pages += 1
                f.found += len(page)
                before = len(self.r_ukeys)
                for c in page:
                    if self.prefilter(c):
                        f.buf.append(c)
                # Some sites ignore the page number and send the same page forever: stop asking after two with nothing new.
                if f.replay > 0:
                    f.replay -= 1
                else:
                    f.stale = f.stale + 1 if len(self.r_ukeys) == before else 0
                if f.stale >= 2:
                    f.ended, f.status = True, "done"
                    self.supply_ev.set()
                    self.changed()
                    break
                f.status = "active"
                self.supply_ev.set()
                self.changed()
                if len(f.buf) < LOW:
                    f.want.set()
        except asyncio.CancelledError:
            if f.fetching:  # cancelled mid-request: the generator is closed, start it again next time
                f.gen, f.fetching = None, False
            raise
        except asyncio.TimeoutError:
            f.ended, f.status, f.error = True, "error", "Took more than two minutes to answer"
        except S.SourceError as e:
            f.ended, f.status, f.error = True, "error", str(e)[:160]
        except Refused as e:
            f.ended, f.status, f.error = True, "error", f"Refused: {e}"
        except Exception as e:
            f.ended, f.status, f.error = True, "error", f"{type(e).__name__}: {str(e)[:140]}"
        self.supply_ev.set()
        self.changed()

    def enough(self):
        if self.opts["mode"] == "best":
            return self.saved + len(self.staged) >= self.gather_target()
        return self.saved >= self.target

    def gather_target(self):
        need = self.target - self.saved
        return self.saved + max(need + 5, math.ceil(need * 2.5)) if need > 0 else self.saved

    async def next_candidate(self):
        while True:
            if self.stopping or self.enough():
                return None
            await self.pause_ev.wait()
            ready = [f for f in self.feeds.values() if f.buf]
            if ready:
                f = random.choices(ready, weights=[x.weight() for x in ready])[0]
                c = f.buf.popleft()
                f.taken += 1
                if len(f.buf) < LOW and not f.ended:
                    f.want.set()
                return f, c
            live = [f for f in self.feeds.values() if not f.ended]
            if not live:
                return None
            for f in live:
                f.want.set()
            self.supply_ev.clear()
            try:
                await asyncio.wait_for(self.supply_ev.wait(), 2)
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------ processing
    async def _worker(self):
        while True:
            got = await self.next_candidate()
            if got is None:
                return
            f, c = got
            try:
                await self.process(f, c)
            except asyncio.CancelledError:
                self._unuse(f, c)
                raise
            except Exception as e:
                self.eng.log(f"run {self.id}: {type(e).__name__}: {e} ({c.url[:120]})")
                self.count("failed_download")
            if self.enough():
                for w in self.workers:
                    if w is not asyncio.current_task():
                        w.cancel()
                return

    def _unuse(self, f, c):
        """A candidate that was taken but never judged goes back, so it is neither lost nor counted twice."""
        if c.extra.get("done"):
            return
        f.buf.appendleft(c)  # its link stays known, so another source cannot bring it in twice
        f.taken = max(0, f.taken - 1)

    @staticmethod
    def _inspect(b):
        with _DECODE:
            rgb, ext, w, h, anim = imaging.decode(b)
            sha = imaging.sha256(b)
            ph = imaging.phash(rgb)
            if ext in ("bmp", "tif"):
                b, ext = imaging.to_png(rgb), "png"
            small = ImageOps.contain(rgb, (900, 900)) if max(w, h) > 900 else rgb
            return {"ext": ext, "w": w, "h": h, "anim": anim, "sha": sha, "ph": ph, "small": small, "bytes": b}

    def _dup_hash(self, sha, ph):
        if sha in self.r_shas:
            return "dup_exact"
        if sha in self.hist["shas"]:
            return "dup_history"
        if imaging.hamming_min(ph, np.array(self.r_hashes, np.int64)) <= self.near:
            return "dup_near"
        if imaging.hamming_min(ph, self.hist["hashes"]) <= self.near:
            return "dup_history"
        if self.eng.index is not None:
            pc_shas, pc_hashes = self.eng.index.snapshot()
            if sha in pc_shas or imaging.hamming_min(ph, pc_hashes) <= self.near:
                return "dup_pc"
        return None

    def _dup_other_runs(self, sha, ph, emb):
        """Runs that are working at the same time: what one saves, the other must not save again."""
        for r in list(self.eng.runs.values()):
            if r is self:  # finished runs count too: this run's history snapshot may predate them
                continue
            if sha in r.r_shas or imaging.hamming_min(ph, np.array(r.r_hashes, np.int64)) <= self.near:
                return True
            if emb is not None and r.r_embs and float((np.stack(r.r_embs) @ emb).max()) >= Judge.SAME:
                return True
        return False

    def _dup_emb(self, e):
        if self.r_embs and float((np.stack(self.r_embs) @ e).max()) >= Judge.SAME:
            return "dup_similar"
        if self.hist["embs"] is not None and float((self.hist["embs"] @ e).max()) >= Judge.SAME:
            return "dup_history"
        return None

    async def _get_judge(self):
        """The judge, once the model is ready. None means relevance is off for this run."""
        clip = self.eng.clip
        if self.judge is not None or self.relevance == "off":
            return self.judge
        o = self.opts
        if not (o["query"] or o["pos"] or o["neg"] or o["without"]) and not (clip is not None and clip.ready):
            return None  # the pictures of a page are all wanted: nothing to wait for
        while clip is not None and clip.status in ("loading", "off") and not self.unchecked:
            if clip.status == "off":
                clip.start()
            self.relevance = "waiting"
            self.message = "Waiting for the matching model"
            self.changed()
            await asyncio.sleep(0.5)
        if clip is None or not clip.ready:
            self.relevance = "off"
            self.message = "Images are not checked for topic in this search"
            self.changed()
            return None
        async with self.lock:
            if self.judge is None:
                pos = await self.eng.ref_embs(self.opts["pos"])
                neg = await self.eng.ref_embs(self.opts["neg"])
                skip = [w for x in self.opts["without"] for w in {x, await self.eng.to_english(x) or x}]
                self.judge = await asyncio.to_thread(Judge, clip, self.opts["query"], skip,
                                                     pos if len(pos) else None, neg if len(neg) else None,
                                                     self.opts["strictness"], self.opts.get("skip_wm", True) and bool(self.opts["query"]), self.english)
                self.relevance = "on"
                if self.message.startswith("Waiting for the matching"):
                    self.message = ""
                self.changed()
        return self.judge

    # ------------------------------------------------------------ judging helpers
    async def _download(self, url, c, max_bytes=None):
        """Original bytes, with Wikimedia's smaller copy when the original is over the size cap. A hiccup of the line or the site gets a second try."""
        kw = {"max_bytes": max_bytes} if max_bytes else {}
        try:
            for last in (False, True):
                try:
                    return (await self.eng.net.fetch_image(url, c.referer or None, **kw))[0]
                except (TooBig, asyncio.CancelledError):
                    raise
                except Refused as e:
                    if last or not re.search(r"HTTP (408|429|5\d\d)", str(e)):
                        raise
                    self.eng.retried += 1
                    await asyncio.sleep(2 + 2 * random.random())
                except Exception:
                    if last:
                        raise
                    self.eng.retried += 1
                    await asyncio.sleep(0.5 + random.random())
        except TooBig:
            alt = wikimedia_thumb(url)
            if not alt:
                raise
            try:
                return (await self.eng.net.fetch_image(alt, c.referer or None, **kw))[0]
            except (Refused, TooBig):  # the original is narrower than that
                return (await self.eng.net.fetch_image(wikimedia_thumb(url, 1920), c.referer or None, **kw))[0]

    async def _get(self, url, c, max_bytes=None):
        """Downloads and inspects. Returns (info, None) or (None, ledger bucket)."""
        try:
            b = await self._download(url, c, max_bytes)
        except asyncio.CancelledError:
            raise
        except Exception:
            if url == c.url and c.extra.get("fallback") and c.extra["fallback"] != url:
                return await self._get(c.extra["fallback"], c, max_bytes)  # e.g. ArtStation without a 4k copy
            return None, "failed_download"
        try:
            return await asyncio.to_thread(self._inspect, b), None
        except imaging.NotImage:
            return None, "not_image"

    def _filters(self, info):
        o = self.opts
        if info["ext"] not in o["types"] and not (info["ext"] == "png" and ("bmp" in o["types"] or "tif" in o["types"])):
            return "filtered"
        if info["anim"] and not o["animated"]:
            return "filtered"
        if info["w"] < o["min_w"] or info["h"] < o["min_h"]:
            return "too_small"
        if not orientation_ok(info["w"], info["h"], o["orientation"]):
            return "filtered"
        return None

    def _dup_outside(self, sha, ph):
        if sha in self.hist["shas"] or imaging.hamming_min(ph, self.hist["hashes"]) <= self.near:
            return "dup_history"
        if self.eng.index is not None:
            pc_shas, pc_hashes = self.eng.index.snapshot()
            if sha in pc_shas or imaging.hamming_min(ph, pc_hashes) <= self.near:
                return "dup_pc"
        return None

    def _dup_phash(self, ph):
        if imaging.hamming_min(ph, np.array(self.r_hashes, np.int64)) <= self.near:
            return "dup_near"
        if imaging.hamming_min(ph, self.hist["hashes"]) <= self.near:
            return "dup_history"
        if self.eng.index is not None:
            _, pc_hashes = self.eng.index.snapshot()
            if imaging.hamming_min(ph, pc_hashes) <= self.near:
                return "dup_pc"
        return None

    async def _judge(self, info):
        """CLIP verdict. Returns (bucket or None, embedding, score, look)."""
        judge = await self._get_judge()
        if judge is None:
            return None, None, 0.0, None
        try:
            emb = await self.eng.batcher.embed(info["small"])
        except Exception as e:
            self.eng.log(f"embed failed: {type(e).__name__}: {e}")
            return None, None, 0.0, None
        ok, reason, score = judge.judge(emb)
        if not ok:
            return reason, emb, score, None
        d = self._dup_emb(emb)
        if d:
            return d, emb, score, None
        look = None
        if getattr(self.eng, "aes_ok", None) is None:
            ok = await asyncio.to_thread(load_aesthetic)
            if getattr(self.eng, "aes_ok", None) is None:
                self.eng.aes_ok = ok
                if not ok:
                    self.eng.log(f"look score is off: {ai.aes_error()}")
        if self.eng.aes_ok:
            look = float(aesthetic(emb[None])[0])
        # Best mode ranks mainly by match; how good it looks only breaks near ties (it favours illustration over photos).
        return None, emb, float(score) + (0.04 * (look - 5.5) if look is not None else 0.0), look

    def _run_dup(self, sha, ph, emb):
        """Workers run side by side: the last check, made under the lock."""
        if sha and sha in self.r_shas:
            return "dup_exact"
        if imaging.hamming_min(ph, np.array(self.r_hashes, np.int64)) <= self.near:
            return "dup_near"
        if emb is not None and self.r_embs and float((np.stack(self.r_embs) @ emb).max()) >= Judge.SAME:
            return "dup_similar"
        if self._dup_other_runs(sha, ph, emb):
            return "dup_history"
        return None

    def _register(self, sha, ph, emb):
        if sha:
            self.r_shas.add(sha)
        self.r_hashes.append(ph)
        if emb is not None:
            self.r_embs.append(emb)

    # ------------------------------------------------------------ one candidate
    async def process(self, f, c):
        o = self.opts
        pre = None
        if c.preview and c.preview != c.url:
            # Judge the small copy first: most rejections then cost a few KB instead of the whole file.
            pre, _ = await self._get(c.preview, c, max_bytes=8 * 1024 * 1024)
        emb = score = look = None
        if pre is not None:
            d = self._dup_phash(pre["ph"])
            if d:
                return self.count(d)
            d, emb, score, look = await self._judge(pre)
            if d:
                return self.count(d)
            if o["mode"] == "best":
                return await self._stage_preview(f, c, pre, emb, score, look)
        info, bad = await self._get(c.url, c)
        if bad and pre is not None and not self._filters(pre):
            info, bad = pre, None  # the original is gone, but the copy that was judged is big enough for what was asked
        if bad:
            return self.count(bad)
        d = self._filters(info) or self._dup_hash(info["sha"], info["ph"])
        if d:
            return self.count(d)
        if pre is None:
            d, emb, score, look = await self._judge(info)
            if d:
                return self.count(d)
        await self._accept(f, c, info, emb, score or 0.0, look)

    async def _accept(self, f, c, info, emb, score, look):
        async with self.lock:
            if self.stopping or self.enough():
                return self._unuse(f, c)  # another worker filled the last place while this one was busy
            d = self._run_dup(info["sha"], info["ph"], emb)
            if d:
                return self.count(d)
            c.extra["done"] = True
            self._register(info["sha"], info["ph"], emb)
            item = {"c": c, "f": f, "info": info, "emb": emb, "score": float(score), "look": look}
            if self.opts["mode"] == "best":
                # Shielded: a worker cancelled now must not lose an image it has already registered.
                t = asyncio.ensure_future(asyncio.to_thread(self._stage, item))
                self.saving.add(t)
                t.add_done_callback(self.saving.discard)
                t.add_done_callback(lambda _t, it=item: (self.staged.append(it), self.changed()) if not _t.exception() else self.count("save_failed"))
                await asyncio.shield(t)
                return
            try:
                name = self._reserve(self.out_ext(info), c, info)
            except OSError as e:
                return self._fail_save(e)
            self.saved += 1
        await self._save_shielded(item, name)

    async def _stage_preview(self, f, c, pre, emb, score, look):
        """Best mode: keep the judged preview; the original is fetched only if it makes the top N."""
        async with self.lock:
            if self.stopping or self.enough():
                return self._unuse(f, c)
            d = self._run_dup(None, pre["ph"], emb)
            if d:
                return self.count(d)
            c.extra["done"] = True
            self._register(None, pre["ph"], emb)
            self.staged.append({"c": c, "f": f, "emb": emb, "score": float(score or 0.0), "look": look, "pre": True, "ph": pre["ph"]})
            self.changed()

    def _fail_save(self, e):
        self.save_error = f"Could not save to {self.folder}: {getattr(e, 'strerror', None) or e}"
        self.message = self.save_error
        self.stopping = True
        return self.count("save_failed")

    def out_ext(self, info):
        fmt = self.eng.store.settings().get("save_format") or "original"
        if fmt == "original" or info["anim"]:
            return info["ext"]
        return fmt

    async def _save_shielded(self, item, name):
        # A worker that is cancelled (target reached, stop) must never leave a counted image unsaved.
        t = asyncio.ensure_future(self._save(item, name))
        self.saving.add(t)
        t.add_done_callback(self.saving.discard)
        await asyncio.shield(t)

    def _stage(self, item):
        d = DATA / "staging" / str(self.id)
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{item['info']['sha'][:16]}.{item['info']['ext']}"
        p.write_bytes(item["info"].pop("bytes"))
        item["staged"] = p
        item["thumb"] = imaging.thumb_bytes(item["info"].pop("small"))

    def _reserve(self, ext, c, info=None):
        """A free file name in the run folder. Names are shared by every run writing to that folder."""
        tpl = self.eng.store.settings().get("name_template") or "{query} {n}"
        reg = self.eng.folder_names(self.folder)
        q = safe_name(self.opts["query"] or self.folder.name or "image", 60)  # short enough that the number is never cut off
        w, h = (info or {}).get("w", 0), (info or {}).get("h", 0)

        def stem_for(n):
            try:
                base = tpl.format(query=q, n=f"{n:03d}", source=c.source, date=time.strftime("%Y-%m-%d"), run=self.id, w=w, h=h)
            except (KeyError, IndexError, ValueError, AttributeError, TypeError):
                base = f"{q} {n:03d}"
            s = safe_name(base, 120)
            return s if f"{n:03d}" in s else safe_name(f"{q} {n:03d}", 120)
        n = reg["next"]
        for _ in range(1_000_000):
            stem = stem_for(n)
            n += 1
            # One number per picture: 001.jpg and 001.png side by side would read as the same image.
            if stem.lower() not in reg["stems"]:
                reg["stems"].add(stem.lower())
                reg["next"] = n
                return stem + "." + ext
        raise OSError("no free file name in " + str(self.folder))

    async def _save(self, item, name):
        try:
            await self._save_inner(item, name)
        except Exception as e:
            self.saved -= 1
            self.count("save_failed")
            self.save_error = f"Could not save to {self.folder}: {getattr(e, 'strerror', None) or e}"
            self.message = self.save_error
            self.eng.log(f"{self.save_error} ({type(e).__name__})")
            self.changed()

    async def _save_inner(self, item, name):
        c, f, info = item["c"], item["f"], item["info"]
        free = await asyncio.to_thread(lambda: shutil.disk_usage(self.folder if self.folder.exists() else self.folder.parent).free)
        if free < LOW_DISK:
            self.stopping = True
            raise OSError(f"the disk is almost full ({free // 1048576} MB free)")
        for _ in range(50):
            path = self.folder / name
            try:
                thumb, size = await asyncio.to_thread(self._write, item, path, name.rsplit(".", 1)[-1])
                break
            except FileExistsError:  # another program took the name: pick the next one
                async with self.lock:
                    name = self._reserve(name.rsplit(".", 1)[-1], c, info)
        else:
            raise OSError("no free file name")
        iid = self.eng.store.add_image({
            "run_id": self.id, "path": str(path), "sha": info["sha"], "phash": int(info["ph"]), "w": info["w"],
            "h": info["h"], "bytes": size, "source": c.source, "url": c.url,
            "ukey": c.extra.get("ukey") or url_key(c.url), "page": c.page, "title": c.title, "license": c.license,
            "author": c.author, "score": round(item["score"], 4), "look": round(item["look"], 3) if item.get("look") is not None else None,
            "emb": item["emb"].astype(np.float32).tobytes() if item["emb"] is not None else None, "created": time.time()})
        tdir = DATA / "thumbs"
        tdir.mkdir(parents=True, exist_ok=True)
        (tdir / f"{iid}.webp").write_bytes(thumb)
        if self.eng.index is not None:
            try:
                st = path.stat()
                self.eng.index.add_saved(str(path), st.st_size, st.st_mtime, info["sha"], int(info["ph"]))
            except OSError:
                pass
        f.saved += 1
        self.ledger["saved"] += 1
        self.changed()
        row = self.eng.store.image(iid)
        row.pop("emb", None)
        self.eng.emit("image", row)

    @staticmethod
    def _write(item, path, ext):
        """Writes the file without ever replacing one that exists (FileExistsError instead). Returns (thumb, size)."""
        info = item["info"]
        path.parent.mkdir(parents=True, exist_ok=True)
        if "staged" in item:
            data = None
            if ext != info["ext"]:
                data = imaging.convert(Path(item["staged"]).read_bytes(), ext)
            else:
                try:
                    os.rename(item["staged"], path)  # refuses to replace on Windows
                    return item["thumb"], path.stat().st_size
                except FileExistsError:
                    raise
                except OSError:  # another drive: copy without replacing below
                    data = Path(item["staged"]).read_bytes()
            with open(path, "xb") as out:
                out.write(data)
            Path(item["staged"]).unlink(missing_ok=True)
            return item["thumb"], len(data)
        data = info["bytes"] if ext == info["ext"] else imaging.convert(info["bytes"], ext)
        with open(path, "xb") as out:
            out.write(data)
        return imaging.thumb_bytes(info["small"]), len(data)

    async def _finish_best(self):
        """Keeps the top N. Originals download side by side, but places go strictly by score, so a fast
        download never beats a better image. A failed one makes room for the next. A second Stop or quitting aborts."""
        items = sorted(self.staged, key=lambda i: -i["score"])
        self.staged = []
        self.finishing = True
        sem = asyncio.Semaphore(max(4, min(64, int(self.eng.store.settings().get("workers") or 32))))
        pos = 0

        async def fetch(it):
            async with sem:
                if self.abort:
                    return "aborted"
                if not it.get("pre"):
                    return None
                info, bad = await self._get(it["c"].url, it["c"])
                if bad:
                    return bad
                # its own preview hash is in this run already, so only history and the PC count here
                d = self._filters(info) or self._dup_outside(info["sha"], info["ph"])
                if d:
                    return d
                it["info"] = info
                return None

        while pos < len(items) and self.saved < self.target and not self.save_error and not self.abort:
            need = self.target - self.saved
            batch = items[pos:pos + need + min(8, need)]  # a few spares in case originals fail
            pos += len(batch)
            results = await asyncio.gather(*[fetch(it) for it in batch])
            saves = []
            for it, res in zip(batch, results):  # batch is in score order
                if res == "aborted":
                    continue
                if res:
                    self.ledger[res] += 1
                    continue
                async with self.lock:
                    if self.saved >= self.target or self.save_error:
                        self.ledger["ranked_out"] += 1
                        continue
                    if it.get("pre"):
                        sha = it["info"]["sha"]
                        if sha in self.r_shas or self._dup_other_runs(sha, it["info"]["ph"], None):
                            self.ledger["dup_exact"] += 1
                            continue
                        self.r_shas.add(sha)
                    try:
                        name = self._reserve(self.out_ext(it["info"]), it["c"], it["info"])
                    except OSError as e:
                        self._fail_save(e)
                        continue
                    self.saved += 1
                    it["_kept"] = True
                saves.append(self._save_shielded(it, name))
            await asyncio.gather(*saves, return_exceptions=True)
            self.changed()
        for it in items[pos:]:
            self.ledger["ranked_out"] += 1
        # what was staged but not kept must not block later runs or a refill of this one
        drop_ph = Counter()
        drop_e, drop_sha = set(), set()
        for it in items:
            if it.get("_kept"):
                continue
            ph = it.get("ph") if it.get("pre") else (it.get("info") or {}).get("ph")
            if ph is not None:
                drop_ph[int(ph)] += 1
            if it.get("emb") is not None:
                drop_e.add(id(it["emb"]))
            if not it.get("pre") and it.get("info"):
                drop_sha.add(it["info"]["sha"])
        async with self.lock:
            keep = []
            for h in self.r_hashes:
                if drop_ph.get(int(h)):
                    drop_ph[int(h)] -= 1
                    continue
                keep.append(h)
            self.r_hashes = keep
            self.r_embs = [e for e in self.r_embs if id(e) not in drop_e]
            self.r_shas -= drop_sha
        for it in items:
            if it.get("staged"):
                try:
                    Path(it["staged"]).unlink(missing_ok=True)
                except OSError:
                    pass
        self.finishing = False
        self.changed()

    # ------------------------------------------------------------ control
    async def main(self):
        self.stopping = False
        self.abort = False
        self.unchecked = False
        if self.judge is None:
            self.relevance = "waiting"
        self.state, self.message = "running", ""
        self.save_error = ""
        self.started = time.time()
        # What other runs saved or removed since this run was made also counts (get more, continue).
        self.hist = await asyncio.to_thread(self.eng.store.history, self.id)
        self.saved = len(self.eng.store.images(self.id))
        ticker = asyncio.ensure_future(self._ticker())
        try:
            if self.opts["query"]:
                self.english = await self.eng.to_english(self.opts["query"])
            self._make_feeds()
            for f in self.feeds.values():
                if not f.ended:
                    f.want.set()
                    f.task = asyncio.ensure_future(self._pager(f))
            n = max(1, min(64, int(self.eng.store.settings().get("workers") or 32)))
            while True:
                self.workers = [asyncio.ensure_future(self._worker()) for _ in range(n)]
                await asyncio.gather(*self.workers, return_exceptions=True)
                while self.saving:
                    await asyncio.gather(*list(self.saving), return_exceptions=True)
                supply_left = any(f.buf or not f.ended for f in self.feeds.values())
                if self.stopping or self.save_error or self.enough() or not supply_left:
                    break
            if self.opts["mode"] == "best":
                self.message = "Picking the best images"
                self.changed()
                await self._finish_best()
            if self.saved >= self.target:
                self.state = "done"
                self.message = f"Saved all {self.saved} images."
            elif self.stopping:
                self.state = "stopped"
                self.message = f"Stopped with {self.saved} of {self.target} saved."
            elif self.save_error:
                self.state = "failed"
                self.message = f"{self.save_error}. {self.saved} of {self.target} saved."
            elif self.opts.get("all") and self.saved:
                self.state, self.target = "done", self.saved
                self.message = f"Saved all {self.saved} images of this page."
            else:
                self.state = "exhausted"
                self.message = self._exhausted_message()
        except Exception as e:
            self.state = "failed"
            self.message = f"The run stopped on an error: {type(e).__name__}: {str(e)[:160]}"
            self.eng.log(self.message)
        finally:
            for f in self.feeds.values():
                if f.task and not f.task.done():
                    f.task.cancel()
            # A source stuck in a request that ignores cancelling must not hold the run (and the line behind it) open.
            busy = [f for f in self.feeds.values() if f.task and not f.task.done()]
            if busy:
                _, still = await asyncio.wait([f.task for f in busy], timeout=10)
                for f in busy:
                    if f.task in still:
                        self.eng.log(f"source {f.key} did not stop within 10 s after the run ended; left behind")
            for f in self.feeds.values():
                if f.status in ("searching", "active", "waiting") and not f.ended:
                    f.status = "paused"
            if self.relevance == "off" and self.opts["query"]:
                self.message += " They were not checked for topic."
            ticker.cancel()
            self.eng.store.update_run(self.id, finished=time.time())
            self._flush(force=True)
            try:
                await asyncio.to_thread(self.eng.write_manifest, str(self.folder))
            except OSError as e:
                self.eng.log(f"loupe.json not written in {self.folder}: {e}")
            self.eng.run_finished(self)

    def _exhausted_message(self):
        bad = [f.error for f in self.feeds.values() if f.error]
        if self.opts["pages"] and not self.opts["query"] and not self.saved and bad and not sum(self.ledger.values()):
            return bad[0]
        rej = [(n, k) for k, n in self.ledger.items() if k != "saved" and n]
        msg = f"Saved {self.saved} of {self.target}: the sources ran out of new images."
        if self.opts.get("all"):
            msg = "No new images on this page."
        if rej:
            n, k = max(rej)
            msg += f" Most were left out as '{BUCKETS.get(k, k)}' ({n})."
            if k in ("too_small", "filtered", "off_topic"):
                msg += " Loosen that filter to get more." if self.opts.get("all") else " Loosen that filter or add sources to get more."
        return msg

    def start(self):
        self.task = asyncio.ensure_future(self.main())
        return self.task

    @property
    def active(self):
        return self.task is not None and not self.task.done()

    def pause(self):
        if self.active:
            self.pause_ev.clear()
            self.state, self.message = "paused", "Paused. Downloads already started finish first."
            self._flush(force=True)

    def resume(self):
        if self.active:
            self.pause_ev.set()
            self.state, self.message = "running", ""
            self._flush(force=True)

    async def stop(self, abort=False):
        if self.active:
            if abort or self.finishing:  # a Stop while picking the best ends the downloads too
                self.abort = True
            self.stopping = True
            self.pause_ev.set()
            for w in self.workers:
                w.cancel()
            await asyncio.gather(self.task, return_exceptions=True)


class Engine:
    def __init__(self, store, clip=None, index=None):
        self.store, self.clip, self.index = store, clip, index
        self.runs = {}
        self.listeners = set()
        self.loop = None
        self.net = None
        self.batcher = Batcher(clip) if clip else None
        self.logs = deque(maxlen=300)
        self._folders = {}
        self.queue = deque()
        self.retried = 0
        self.on_finished = None  # the window lets the taskbar button blink
        store.mark_interrupted()

    def folder_names(self, folder):
        """Names in a run folder, read from disk once, then kept up to date by every run that writes there."""
        key = os.path.normcase(str(folder))
        reg = self._folders.get(key)
        if reg is None:
            Path(folder).mkdir(parents=True, exist_ok=True)
            stems, top = set(), 0
            with os.scandir(folder) as it:
                for e in it:
                    stem = e.name.rsplit(".", 1)[0].lower()
                    stems.add(stem)
                    m = re.search(r"(\d+)$", stem)
                    if m:
                        top = max(top, int(m.group(1)))
            reg = self._folders[key] = {"stems": stems, "next": 1 if top > 100000 else top + 1}
        return reg

    def bind(self, loop, watch=True):
        self.loop = loop
        self.net = Net()
        self._queue_task = loop.create_task(self.queue_loop())
        if watch:
            self._watch_task = loop.create_task(self.watch_loop())

    def log(self, msg):
        self.logs.append(f"{time.strftime('%H:%M:%S')} {msg}")

    def emit(self, kind, data):
        """Safe from any thread."""
        if not self.loop:
            return
        msg = {"type": kind, "data": data}
        for q in list(self.listeners):
            try:
                self.loop.call_soon_threadsafe(q.put_nowait, msg)
            except RuntimeError:
                pass

    async def to_english(self, text):
        if self.net is None or not hasattr(self.net, "get"):
            return ""
        s = self.store.settings()
        if self._tokens is None and (MODEL_DIR / "tokenizer.json").is_file():
            try:
                self._tokens = await asyncio.to_thread(Tokens, MODEL_DIR / "tokenizer.json")
            except (OSError, ValueError, KeyError):
                pass  # still being downloaded
        return await english(self.net, self.store, text, s.get("lang") or self.own_language, tokens=self._tokens)

    _tokens = None

    own_language = "en"

    # ------------------------------------------------------------ runs
    def folder_for(self, opts):
        base = Path(self.store.settings().get("out_dir") or (Path.home() / "Pictures" / "Loupe"))
        name = opts["query"]
        if not name and opts["pages"]:
            p = up.urlsplit(opts["pages"][0])
            last = [x for x in up.unquote(p.path).split("/") if x]
            name = (p.hostname or "").removeprefix("www.") + (" " + " ".join(last[-2:]) if last else "")
        return base / safe_name(name or "examples")

    async def start_run(self, raw, queue=False):
        """Starts a run. With queue=True it waits in line while another run is working."""
        opts = clean_opts(raw, self.store.settings())
        folder = self.folder_for(opts)
        rid = self.store.new_run(opts["query"], opts, str(folder), opts["target"])
        run = self.runs[rid] = Run(self, rid, opts, folder)
        if queue and (self.queue or any(r.active for r in self.runs.values() if r is not run)):
            run.state, run.message = "queued", "Waiting for the search before it to finish"
            self.queue.append(rid)
            self.store.update_run(rid, state="queued")
            run.changed()
            run._flush(force=True)
        else:
            run.start()
        return rid

    def run_finished(self, run):
        """Called by every run when it ends: starts the next search in line."""
        self.pump()
        if self.on_finished and not run.stopping:
            try:
                self.on_finished(run)
            except Exception as e:
                self.log(f"on_finished: {e}")

    def pump(self):
        """Starts the next search in line when nothing is working. Safe to call any time."""
        if any(r.active for r in self.runs.values()):
            return
        while self.queue:
            nxt = self.runs.get(self.queue.popleft())
            if nxt is not None and nxt.state == "queued" and not nxt.active:
                nxt.start()
                return

    async def queue_loop(self):
        # A line must never stall, whatever ended the run before it (a crash, a stop, a closed window).
        while True:
            await asyncio.sleep(2)
            try:
                self.pump()
            except Exception as e:
                self.log(f"queue: {type(e).__name__}: {e}")

    def unqueue(self, rid):
        if rid not in self.queue:  # left over from a closed Loupe: only the stored state says queued
            r = self.store.run(rid) if hasattr(self.store, "run") else None
            if r and r["state"] == "queued":
                self.store.update_run(rid, state="stopped")
                return True
        if rid in self.queue:
            self.queue.remove(rid)
            run = self.runs.get(rid)
            if run:
                run.state, run.message = "stopped", "Taken out of the line before it started."
                self.store.update_run(rid, state="stopped")
                run._flush(force=True)
            return True
        return False

    async def watch_loop(self):
        """Searches marked 'check daily' get their new images once a day while Loupe is open."""
        while True:
            try:
                await self.watch_tick()
            except Exception as e:
                self.log(f"watch: {type(e).__name__}: {e}")
            await asyncio.sleep(600)

    async def watch_tick(self, now=None):
        now = now or time.time()
        started = []
        for r in self.store.q("select id, opts, state, finished, created from runs where state not in ('hidden', 'queued')"):
            try:
                o = json.loads(r["opts"] or "{}")
            except ValueError:
                continue
            last = r["finished"] or r["created"] or 0
            live = self.runs.get(r["id"])
            if o.get("watch") and now - last >= WATCH_EVERY and not (live and live.active) and r["id"] not in self.queue:
                await self.more(r["id"], int(o.get("watch_n") or 25), queue=True)
                started.append(r["id"])
        return started

    def set_watch(self, rid, on, n=None):
        r = self.store.run(rid)
        if not r:
            raise KeyError(rid)
        o = json.loads(r["opts"] or "{}")
        o["watch"] = bool(on)
        if n:
            o["watch_n"] = max(1, min(1000, int(n)))
        self.store.update_run(rid, opts=o)
        if rid in self.runs:
            self.runs[rid].opts.update(watch=o["watch"], watch_n=o.get("watch_n", 25))
        return o

    def get(self, rid):
        return self.runs.get(rid)

    async def more(self, rid, k, queue=False):
        k = max(1, min(10000, int(k)))
        run = self.runs.get(rid) or await self._revive(rid)
        run.target = max(run.target, len(self.store.images(rid))) + k
        run.opts["all"] = False
        self.store.update_run(rid, target=run.target)
        if not run.active:
            for f in run.feeds.values():   # pages the source already said were the last stay finished
                if f.status == "paused":
                    f.status = "waiting"
            if queue and (self.queue or any(r.active for r in self.runs.values())):
                run.state, run.message = "queued", "Waiting for the search before it to finish"
                self.queue.append(rid)
                run._flush(force=True)
            else:
                run.start()
        else:
            run.changed()
        return run.view()

    async def cont(self, rid):
        run = self.runs.get(rid) or await self._revive(rid)
        if not run.active:
            run.start()
        return run.view()

    async def _revive(self, rid):
        r = self.store.run(rid)
        if not r:
            raise KeyError(rid)
        opts = json.loads(r["opts"] or "{}")
        opts = clean_opts(opts, self.store.settings())  # keeps watch, subs and free-only too
        opts["target"] = r["target"] or opts["target"]
        run = self.runs[rid] = Run(self, rid, opts, r["folder"])
        run.ledger.update(json.loads(r["ledger"] or "{}"))
        return run

    def view(self, rid):
        run = self.runs.get(rid)
        if run:
            return run.view()
        r = self.store.run(rid)
        if not r:
            return None
        return {"id": rid, "query": r["query"], "state": r["state"], "message": "", "target": r["target"],
                "saved": len(self.store.images(rid)), "staged": 0, "mode": json.loads(r["opts"] or "{}").get("mode", "fast"),
                "label": label_of(json.loads(r["opts"] or "{}")), "english": "", "all": bool(json.loads(r["opts"] or "{}").get("all")), "ledger": json.loads(r["ledger"] or "{}"), "folder": r["folder"], "relevance": "",
                "sources": list(json.loads(r["sources"] or "{}").values()), "seconds": 0}

    async def stop_all(self):
        for t in (getattr(self, "_watch_task", None), getattr(self, "_queue_task", None)):
            if t:
                t.cancel()
        for rid in list(self.queue):
            try:
                self.store.update_run(rid, state="interrupted")
            except Exception:
                pass
        self.queue.clear()
        try:  # the window waits about 15 s for the server, so this must end well before that
            await asyncio.wait_for(asyncio.gather(*[r.stop(abort=True) for r in self.runs.values() if r.active],
                                                  return_exceptions=True), 10)
        except asyncio.TimeoutError:
            self.log("stop_all: runs did not stop within 10 s")
        if self.net:
            await self.net.close()

    # ------------------------------------------------------------ examples (references)
    async def ref_embs(self, ids):
        out = []
        for i in ids:
            r = self.store.q("select id, path, emb from refs where id=?", (i,))
            if not r:
                continue
            r = r[0]
            if r["emb"]:
                out.append(np.frombuffer(r["emb"], np.float32))
                continue
            if self.clip is None or not self.clip.ready or not os.path.exists(r["path"]):
                continue
            from PIL import Image
            img = await asyncio.to_thread(lambda p=r["path"]: Image.open(p).convert("RGB"))
            e = (await asyncio.to_thread(self.clip.image_emb, [img]))[0]
            self.store.x("update refs set emb=? where id=?", (e.astype(np.float32).tobytes(), i))
            out.append(e)
        return np.stack(out) if out else np.zeros((0, 768), np.float32)

    async def add_ref_bytes(self, b, url=""):
        info = await asyncio.to_thread(Run._inspect, b)
        d = DATA / "refs"
        d.mkdir(parents=True, exist_ok=True)
        rid = self.store.x("insert into refs(path, url, created) values(?,?,?)", ("", url, time.time()))
        p = d / f"{rid}.jpg"
        small = info["small"]
        await asyncio.to_thread(small.save, str(p), "JPEG", quality=90)
        self.store.x("update refs set path=? where id=?", (str(p), rid))
        if self.clip is not None and self.clip.ready:
            await self.ref_embs([rid])
        return {"id": rid, "url": url}

    async def add_ref_url(self, url, referer=None):
        b, _ = await self.net.fetch_image(url, referer)
        return await self.add_ref_bytes(b, url)

    async def add_ref_file(self, path, emb=None):
        r = await self.add_ref_bytes(await asyncio.to_thread(Path(path).read_bytes), "")
        if emb:
            self.store.x("update refs set emb=? where id=?", (emb, r["id"]))
        return r

    async def add_ref_image(self, iid):
        im = self.store.image(iid)
        if not im or not os.path.exists(im["path"]):
            raise KeyError(iid)
        b = await asyncio.to_thread(Path(im["path"]).read_bytes)
        r = await self.add_ref_bytes(b, im["url"] or "")
        if im["emb"]:
            self.store.x("update refs set emb=? where id=?", (im["emb"], r["id"]))
        return r

    async def preview(self, query, keys=None, limit=60):
        """A quick look at what the fast sources find, to pick examples from."""
        fast = ["pinterest", "deviantart", "wallhaven", "flickr", "tumblr", "pixabay"]
        keys = [k for k in (keys or []) if k in fast] or fast
        sopts = {"safe": bool(self.store.settings().get("safe", True))}

        async def first(k):
            gen = S.SOURCES[k][3](self.net, query, sopts)
            try:
                return await asyncio.wait_for(gen.__anext__(), 15)
            finally:
                try:
                    await gen.aclose()
                except Exception:
                    pass
        pages = await asyncio.gather(*[first(k) for k in keys], return_exceptions=True)
        lists = [p if isinstance(p, list) else [] for p in pages]
        errors = {k: f"{type(p).__name__}: {p}"[:120] for k, p in zip(keys, pages) if not isinstance(p, list)}
        out, seen = [], set()
        for i in range(max((len(x) for x in lists), default=0)):
            for lst in lists:
                if i < len(lst):
                    c = lst[i]
                    k = url_key(c.url)
                    if k in seen:
                        continue
                    seen.add(k)
                    out.append({"url": c.url, "thumb": c.thumb or c.url, "referer": c.referer, "source": c.source,
                                "title": c.title, "w": c.width, "h": c.height})
            if len(out) >= limit:
                break
        return {"items": out[:limit], "errors": errors}

    # ------------------------------------------------------------ library
    def write_manifest(self, folder):
        # Two runs finishing into one folder at once: Windows refuses the second replace while the first is
        # in it, which left a .tmp file behind (seen in tests). One writer at a time, and no leftovers.
        with _MANIFEST_LOCK:
            tmps = []
            try:
                self._write_manifest(folder, tmps)
            finally:
                for t in tmps:
                    try:
                        os.remove(t)
                    except OSError:
                        pass

    def _write_manifest(self, folder, tmps):
        if not self.store.settings().get("write_info", True) or not os.path.isdir(folder):
            return
        rows = self.store.folder_images(folder)
        items = [{"file": os.path.basename(r["path"]), "query": r["query"], "source": r["source"], "url": r["url"],
                  "page": r["page"], "title": r["title"], "license": r["license"], "author": r["author"],
                  "width": r["w"], "height": r["h"], "bytes": r["bytes"], "sha256": r["sha"], "score": r["score"]}
                 for r in rows]
        tmp = os.path.join(folder, f"loupe.json.{os.getpid()}.{threading.get_ident()}.tmp")
        tmps.append(tmp)
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"made_by": "Loupe", "images": items}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(folder, "loupe.json"))
        # A plain credits list: what you need to credit or check before using the pictures.
        lines = ["Credits for the images in this folder (written by Loupe).", ""]
        for it in items:
            bits = [it["file"]]
            if it["title"]:
                bits.append(f'"{it["title"]}"')
            if it["author"]:
                bits.append("by " + it["author"])
            bits.append(f'licence: {it["license"] or "unknown, check the page before reuse"}')
            bits.append(it["page"] or it["url"] or "")
            lines.append(" | ".join(b for b in bits if b))
        tmp2 = os.path.join(folder, f"CREDITS.txt.{os.getpid()}.{threading.get_ident()}.tmp")
        tmps.append(tmp2)
        with open(tmp2, "w", encoding="utf-8", newline="\r\n") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(tmp2, os.path.join(folder, "CREDITS.txt"))
