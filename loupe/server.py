"""Local HTTP server for the window: 127.0.0.1 only, per-launch token, Host check, SSE for live events."""
import asyncio
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import webbrowser
import zipfile
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse

from . import __version__, imaging
from . import sources as S
from .engine import BUCKETS, clean_opts, label_of, safe_name
from .english import readings
from .store import DATA, DEFAULTS, DOWNLOADS

UI = Path(__file__).resolve().parent / "ui"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
REPO = "Anomo1/Loupe"
LANGS = ("", "en", "es", "fr", "de", "nl", "pt", "zh", "ja", "ru")
MAX_UPLOAD = 40 * 1024 * 1024


def _unique(path):
    path = Path(path)
    if not path.exists():
        return path
    for i in range(2, 10000):
        p = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not p.exists():
            return p
    raise OSError("no free file name")


def newer(tag, mine):
    """Is this version number higher than ours?"""
    nums = lambda s: [int(x) for x in re.findall(r"\d+", s)[:3]]  # noqa: E731
    return bool(nums(tag)) and nums(tag) > nums(mine)


def csv_cell(v):
    """Spreadsheets run a cell that starts with = + - @ (or a tab or CR) as a formula: a quote makes it plain text."""
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def create_app(ctx):
    """ctx: object with store, engine, clip, index, searx, token, port, pick_folder (optional)."""
    store, eng = ctx.store, ctx.engine

    @asynccontextmanager
    async def lifespan(_app):
        eng.bind(asyncio.get_running_loop())
        if getattr(ctx, "on_start", None):
            ctx.on_start()
        looking = asyncio.ensure_future(look_for_update())
        yield
        looking.cancel()
        await eng.stop_all()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    proxy_cache = OrderedDict()
    trash = DATA / "trash"

    news = {"version": "", "url": ""}

    async def look_for_update():
        """Once a day: is there a newer version? Only GitHub is asked, and only for the number."""
        while getattr(ctx, "updates", False):
            try:
                if store.settings().get("updates", True):
                    last = store.note("update") or {}
                    if time.time() - last.get("at", 0) > 86400:
                        r = await eng.net.get(f"https://api.github.com/repos/{REPO}/releases/latest", tries=1, headers={"Accept": "application/vnd.github+json"})
                        tag = str(r.json().get("tag_name") or "") if r.status_code == 200 else ""
                        last = {"at": time.time(), "tag": tag if re.fullmatch(r"v?[\d.]{1,20}", tag) else ""}
                        store.set_note("update", last)
                    if newer(last.get("tag", ""), __version__):
                        news.update(version=last["tag"].lstrip("v"), url=f"https://github.com/{REPO}/releases/latest")
                        eng.emit("update", news)
            except Exception as e:
                eng.log(f"update check: {type(e).__name__}")
            await asyncio.sleep(3 * 3600)

    def allowed_host(h):
        return h in (f"127.0.0.1:{ctx.port}", f"localhost:{ctx.port}")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # DNS rebinding: a web page may point any name at 127.0.0.1, but it cannot fake the Host header.
        if not allowed_host(request.headers.get("host", "")):
            return Response("wrong host", status_code=403)
        path = request.url.path
        if path.startswith("/api/") or path == "/":
            given = request.headers.get("x-loupe-token") or request.query_params.get("t") or ""
            if not hmac.compare_digest(given, ctx.token):
                return Response("missing or wrong token", status_code=403)
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if path == "/":
            resp.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        return resp

    async def body(request, limit=200_000):
        raw = await request.body()
        if len(raw) > limit:
            raise HTTPException(413, "Too much data")
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            raise HTTPException(400, "Not JSON")

    def pc_row(iid):
        """A picture of the PC index. It has a negative number, so it can never be mistaken for one Loupe saved (and never be removed)."""
        r = store.q("select l.rowid as id, l.path, l.size as bytes, l.mtime as created, p.w, p.h, p.emb from localfiles l left join pcwords p on p.path=l.path "
                    "where l.rowid=?", (-iid,))
        if not r:
            return None
        d = dict(r[0], id=iid, source="This PC", removed=0, title="", url="", page="", license="", author="", score=None, look=None, run_id=0)
        try:
            d["path"] = os.path.realpath(d["path"])  # the index keeps small letters
        except OSError:
            pass
        return d if os.path.isfile(d["path"]) else None

    def img_row(iid):
        r = store.image(int(iid)) if int(iid) > 0 else pc_row(int(iid))
        if not r:
            raise HTTPException(404, "No such image")
        return r

    # ------------------------------------------------------------ page and state
    @app.get("/")
    async def index():
        html = (UI / "index.html").read_text(encoding="utf-8")
        lang = store.settings().get("lang") or eng.own_language
        lang = lang if lang in LANGS and lang else "en"
        return HTMLResponse(html.replace('<html lang="en">', f'<html lang="{lang}">').replace("__V__", __version__))

    @app.get("/ui/{name}")
    async def ui_file(name: str):
        if not re.fullmatch(r"[\w.-]+\.(css|js|svg|ico|png|woff2)", name):
            raise HTTPException(404)
        p = UI / name
        if not p.is_file():
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "no-cache"})

    def ids_of(b, limit=5000):
        return [int(i) for i in (b.get("ids") or [])[:limit] if re.fullmatch(r"-?\d{1,18}", str(i))]

    def runs_list():
        out = []
        for r in store.runs():
            if r["state"] == "hidden":
                continue
            live = eng.get(r["id"])
            out.append({"id": r["id"], "query": label_of(r["opts"]) if not r["query"] else r["query"], "all": bool((live.opts if live else r["opts"]).get("all")), "state": live.state if live else r["state"],
                        "target": live.target if live else r["target"], "saved": live.saved if live else r["saved"],
                        "cover": r["cover"], "created": r["created"], "mode": r["opts"].get("mode", "fast"),
                        "folder": r["folder"]})
        return out

    def parts():
        """How the parts that work in the background are doing right now."""
        return {
            "clip": ctx.clip.view() if hasattr(ctx.clip, "view") else {"status": ctx.clip.status if ctx.clip else "off", "detail": "", "done": 0, "total": 0},
            "pcwords": dict(ctx.pcwords.state) if getattr(ctx, "pcwords", None) else {"status": "off", "done": 0, "total": 0},
            "index": dict(ctx.index.state) if ctx.index else {"status": "off"},
        }

    @app.get("/api/state")
    async def state():
        s = store.settings()
        return {
            "version": __version__, "settings": s, "defaults": DEFAULTS, "buckets": BUCKETS,
            "sources": [{"key": k, "label": v[0], "group": v[1], "default": v[2]} for k, v in S.SOURCES.items()
                        if k != "searxng" or (ctx.searx and ctx.searx.status != "absent")],
            "runs": runs_list(),
            **parts(), "update": news, "language": eng.own_language,
            "searxng": ctx.searx.status if ctx.searx else "absent",
            "can_pick_folder": bool(getattr(ctx, "pick_folder", None)),
            "downloads": str(DOWNLOADS),
        }

    @app.post("/api/settings")
    async def settings(request: Request):
        patch = await body(request)
        clean = {}
        for k, v in patch.items():
            if k not in DEFAULTS:
                continue
            if k in ("out_dir",):
                v = str(v).strip()
                if not v or not os.path.isabs(v):
                    raise HTTPException(400, "Choose a full folder path, like C:\\Users\\you\\Pictures\\Loupe.")
            elif k == "pc_folders":
                v = [str(x).strip() for x in (v or []) if str(x).strip()]
                bad = [x for x in v if not os.path.isabs(x)]
                if bad:
                    raise HTTPException(400, f"Not a full folder path: {bad[0]}")
            elif k == "name_template":
                v = str(v).strip()[:120]
                if "{n}" not in v:
                    raise HTTPException(400, "The file name must contain {n} so every file gets its own number.")
            elif k == "workers":
                try:
                    v = max(1, min(64, int(v)))
                except (TypeError, ValueError):
                    raise HTTPException(400, "Downloads at once must be a number from 1 to 64.")
            elif k == "near_dup":
                if v not in ("loose", "normal", "strict"):
                    raise HTTPException(400, "Unknown duplicate setting.")
            elif k == "blocked":
                v = sorted({re.sub(r"^https?://", "", str(x).strip().lower()).split("/")[0] for x in v if str(x).strip()})
            elif k == "sources":
                v = [x for x in (v or []) if x in S.SOURCES] if v is not None else None
            elif k == "save_format":
                if v not in ("original", "jpg", "png", "webp"):
                    raise HTTPException(400, "Save as must be original, jpg, png or webp.")
            elif k == "lang":
                if v not in LANGS:
                    raise HTTPException(400, "Unknown language.")
            elif k == "signin":
                v = str(v or "").strip().strip('"')
                if v and v != "firefox" and not (os.path.isabs(v) and os.path.isfile(v)):
                    raise HTTPException(400, "That cookies.txt file was not found.")
            elif isinstance(DEFAULTS[k], bool):
                v = bool(v)
            clean[k] = v
        old = store.settings()
        store.set_settings(clean)
        if "pc_folders" in clean and clean["pc_folders"] != old.get("pc_folders") and ctx.index:
            ctx.index.start(clean["pc_folders"])
        if getattr(ctx, "pcwords", None) and ("pc_words" in clean or "pc_folders" in clean):
            ctx.pcwords.start() if store.settings()["pc_words"] else ctx.pcwords.stop()
        return store.settings()

    @app.post("/api/model/start")
    async def model_start():
        """Try the matching model again (after a failed download)."""
        if ctx.clip:
            ctx.clip.start()
        return {"ok": True}

    @app.post("/api/update/open")
    async def update_open():
        if news["url"]:
            await asyncio.to_thread(webbrowser.open, news["url"])
        return {"ok": bool(news["url"])}

    @app.post("/api/pick-file")
    async def pick_file():
        if not getattr(ctx, "pick_file", None):
            raise HTTPException(400, "Type the file path instead.")
        return {"path": await asyncio.to_thread(ctx.pick_file)}

    @app.post("/api/pick-folder")
    async def pick_folder():
        if not getattr(ctx, "pick_folder", None):
            raise HTTPException(400, "Type the folder path instead.")
        return {"path": await asyncio.to_thread(ctx.pick_folder)}

    # ------------------------------------------------------------ live events
    @app.get("/api/events")
    async def events(request: Request):
        q = asyncio.Queue(maxsize=2000)
        eng.listeners.add(q)

        async def gen():
            try:
                yield "retry: 1500\n\n"
                for kind, data in {**parts(), "searxng": {"status": ctx.searx.status if ctx.searx else "absent"}}.items():  # what changed before this page listened
                    yield f"event: {kind}\ndata: {json.dumps(data)}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        msg = await asyncio.wait_for(q.get(), 15)
                        yield f"event: {msg['type']}\ndata: {json.dumps(msg['data'])}\n\n"
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
            finally:
                eng.listeners.discard(q)
        return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    # ------------------------------------------------------------ examples
    @app.post("/api/preview")
    async def preview(request: Request):
        b = await body(request)
        q = re.sub(r"\s+", " ", str(b.get("query") or "")).strip()[:200]
        if not q:
            raise HTTPException(400, "Type what you are looking for first.")
        return await eng.preview(q, b.get("sources"))

    @app.get("/api/proxy")
    async def proxy(u: str, r: str = ""):
        """Small preview of a remote image, fetched here (sites refuse hotlinks and the page has a strict CSP)."""
        if not re.match(r"^https?://", u) or (r and not re.match(r"^https?://", r)):
            raise HTTPException(400, "Not a web address")
        if u in proxy_cache:
            proxy_cache.move_to_end(u)
            data = proxy_cache[u]
        else:
            try:
                raw, _ = await eng.net.fetch_image(u, r or None, max_bytes=15 * 1024 * 1024)
                data = await asyncio.to_thread(lambda: imaging.thumb_bytes(imaging.decode(raw)[0], 320))
            except Exception as e:
                raise HTTPException(502, f"Could not load the preview: {type(e).__name__}")
            proxy_cache[u] = data
            while len(proxy_cache) > 400:
                proxy_cache.popitem(last=False)
        return Response(data, media_type="image/webp", headers={"Cache-Control": "private, max-age=3600"})

    @app.post("/api/refs")
    async def add_ref(request: Request):
        b = await body(request)
        try:
            if b.get("image_id"):
                iid = int(b["image_id"])
                if iid < 0:
                    r = img_row(iid)
                    return await eng.add_ref_file(r["path"], r["emb"])
                return await eng.add_ref_image(iid)
            url = str(b.get("url") or "").strip()
            if not re.match(r"^https?://", url):
                raise HTTPException(400, "Paste a web address of an image (starting with http).")
            ref = str(b.get("referer") or "")
            return await eng.add_ref_url(url, ref if re.match(r"^https?://", ref) else None)
        except HTTPException:
            raise
        except imaging.NotImage:
            raise HTTPException(400, "That address is not an image.")
        except KeyError:
            raise HTTPException(404, "That image is gone.")
        except Exception as e:
            raise HTTPException(502, f"Could not get that image ({type(e).__name__}: {str(e)[:80]}).")

    @app.post("/api/refs/upload")
    async def upload_ref(request: Request):
        if int(request.headers.get("content-length") or 0) > MAX_UPLOAD:
            raise HTTPException(413, "That file is over 40 MB.")
        raw = await request.body()
        if not raw or len(raw) > MAX_UPLOAD:
            raise HTTPException(400, "Empty or too large file.")
        try:
            return await eng.add_ref_bytes(raw, "")
        except imaging.NotImage:
            raise HTTPException(400, "That file is not an image Loupe can read.")

    @app.get("/api/refs/{rid}/img")
    async def ref_img(rid: int):
        r = store.q("select path from refs where id=?", (rid,))
        if not r or not os.path.isfile(r[0]["path"]):
            raise HTTPException(404)
        return FileResponse(r[0]["path"], media_type="image/jpeg")

    # ------------------------------------------------------------ runs
    @app.get("/api/runs")
    async def runs():
        return runs_list()

    @app.post("/api/runs")
    async def new_run(request: Request):
        b = await body(request)
        queries = [re.sub(r"\s+", " ", str(q)).strip() for q in (b.pop("queries", None) or [])]
        queries = [q for q in dict.fromkeys(queries) if q][:50]
        try:
            if len(queries) > 1:
                for q in queries:  # check every line before starting any
                    clean_opts({**b, "query": q}, store.settings())
                ids = [await eng.start_run({**b, "query": q}, queue=True) for q in queries]
                return {"id": ids[0], "ids": ids}
            if queries:
                b["query"] = queries[0]
            rid = await eng.start_run(b)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"id": rid}

    @app.get("/api/runs/{rid}")
    async def run_detail(rid: int):
        v = eng.view(rid)
        if not v:
            raise HTTPException(404, "No such run")
        r = store.run(rid)
        v["opts"] = json.loads(r["opts"] or "{}")
        v["images"] = store.images(rid)
        v["created"] = r["created"]
        return v

    async def control(rid, action):
        run = eng.get(rid)
        if action == "pause" and run:
            run.pause()
        elif action == "resume" and run:
            run.resume()
        elif action == "stop" and run:
            await run.stop()
        elif action == "unchecked" and run:
            run.unchecked = True
        elif action == "continue":
            try:
                return await eng.cont(rid)
            except KeyError:
                raise HTTPException(404, "No such run")
        elif not run:
            raise HTTPException(409, "That run is not active.")
        return run.view()

    @app.post("/api/runs/{rid}/{action}")
    async def run_action(rid: int, action: str, request: Request):
        if action in ("pause", "resume", "stop", "continue", "unchecked"):
            return await control(rid, action)
        if action == "more":
            b = await body(request)
            try:
                return await eng.more(rid, int(b.get("n") or 25))
            except KeyError:
                raise HTTPException(404, "No such run")
            except (TypeError, ValueError):
                raise HTTPException(400, "How many more must be a number.")
        r = store.run(rid)
        if not r:
            raise HTTPException(404, "No such run")
        if action == "forget":
            run = eng.get(rid)
            if run and run.active:
                await run.stop()
            # The images stay in history, so they still count as already found.
            store.update_run(rid, state="hidden")
            eng.runs.pop(rid, None)
            return {"ok": True}
        if action == "unqueue":
            return {"ok": eng.unqueue(rid)}
        if action == "watch":
            b = await body(request)
            o = eng.set_watch(rid, bool(b.get("on")), b.get("n"))
            return {"watch": o["watch"], "watch_n": o.get("watch_n", 25)}
        if action == "links":
            return await export_links(rid, r)
        if action == "export":
            return await export_training(rid, r, await body(request))
        if action == "open":
            if not os.path.isdir(r["folder"]):
                raise HTTPException(404, "The folder is not there any more.")
            os.startfile(r["folder"])
            return {"ok": True}
        if action == "zip":
            ims = store.images(rid)
            return await zip_images(ims, r["query"] or "images")
        raise HTTPException(404, "Unknown action")

    async def export_links(rid, r):
        """Every image of the run as a CSV list (file, address, page, licence...) in Downloads."""
        import csv
        ims = store.images(rid)
        if not ims:
            raise HTTPException(400, "There are no images in this search yet.")
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        out = _unique(DOWNLOADS / f"{safe_name(r['query'] or 'images')} links (Loupe).csv")

        def work():
            with open(out, "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["file", "image_url", "page", "source", "title", "author", "licence", "width", "height"])
                cell = csv_cell
                for i in ims:
                    w.writerow([cell(os.path.basename(i["path"])), cell(i["url"]), cell(i["page"]), cell(i["source"]),
                                cell(i["title"]), cell(i["author"]), cell(i["license"]), i["w"], i["h"]])
        await asyncio.to_thread(work)
        return {"path": str(out), "count": len(ims)}

    async def export_training(rid, r, opts):
        """A training set for LoRA tools: square crops at one size, a caption .txt per image, kohya folder name, zipped."""
        ims = [i for i in store.images(rid) if os.path.isfile(i["path"])]
        if not ims:
            raise HTTPException(400, "There are no images in this search yet.")
        try:
            size = int(opts.get("size") or 1024)
            repeats = max(1, min(100, int(opts.get("repeats") or 10)))
        except (TypeError, ValueError):
            raise HTTPException(400, "Size and repeats must be numbers.")
        if size not in (512, 768, 1024, 1536):
            raise HTTPException(400, "Size must be 512, 768, 1024 or 1536.")
        crop = opts.get("crop", True) is not False
        trigger = re.sub(r"[^\w -]", "", str(opts.get("trigger") or "")).strip()[:40]
        query = r["query"] or "images"
        folder = f"{repeats}_{safe_name(trigger or query, 40).replace(' ', '_')}"
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        out = _unique(DOWNLOADS / f"{safe_name(query)} training set (Loupe).zip")

        def caption(i):
            bits = [trigger] if trigger else []
            bits.append(query)
            t = re.sub(r"\s+", " ", (i["title"] or "")).strip()
            if t and len(t) < 160 and t.lower() != query.lower():
                bits.append(t)
            return ", ".join(bits)

        def work():
            from PIL import Image
            tmp = out.with_suffix(".zip.part")
            n = 0
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for k, i in enumerate(ims, 1):
                    try:
                        with Image.open(i["path"]) as src:
                            im, icc = imaging.upright(src, flat=True)
                            if crop:
                                im = imaging.square_crop(im, size)
                            else:
                                im.thumbnail((size, size), Image.LANCZOS)
                            buf = io.BytesIO()
                            im.save(buf, "PNG", **({"icc_profile": icc} if icc else {}))
                    except Exception:
                        continue
                    stem = f"{k:04d}"
                    z.writestr(f"{folder}/{stem}.png", buf.getvalue())
                    z.writestr(f"{folder}/{stem}.txt", caption(i))
                    n += 1
                z.writestr("README.txt", f"Made by Loupe from the search '{query}'. {n} images, {size} px"
                           f"{', square crops' if crop else ''}. The folder name '{folder}' means {repeats} repeats per epoch in kohya_ss; "
                           "move it into your training images folder. Captions are in the .txt next to each image.\r\n"
                           "Check the licence of each image (CREDITS.txt in the search folder) before you publish a model.\r\n")
            os.replace(tmp, out)
            return n
        n = await asyncio.to_thread(work)
        return {"path": str(out), "count": n}

    async def zip_images(ims, name):
        files = [i["path"] for i in ims if os.path.isfile(i["path"])]
        if not files:
            raise HTTPException(400, "There are no images to zip.")
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        out = _unique(DOWNLOADS / f"{safe_name(name)} (Loupe).zip")

        def work():
            tmp = out.with_suffix(".zip.part")
            names = set()
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
                for f in files:
                    n = os.path.basename(f)
                    while n.lower() in names:
                        n = "_" + n
                    names.add(n.lower())
                    z.write(f, n)
            os.replace(tmp, out)
        await asyncio.to_thread(work)
        return {"path": str(out), "count": len(files)}

    # ------------------------------------------------------------ images
    @app.get("/api/img/{iid}")
    async def img(iid: int):
        r = img_row(iid)
        p = r["path"] if not r["removed"] else str(trash / f"{iid}{Path(r['path']).suffix}")
        if not os.path.isfile(p):
            raise HTTPException(404, "The file is not there any more.")
        return FileResponse(p, headers={"Cache-Control": "private, max-age=600"})

    @app.get("/api/thumb/{iid}")
    async def thumb(iid: int):
        p = DATA / "thumbs" / f"{iid}.webp"
        if not p.is_file():
            raise HTTPException(404)
        return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})

    pc_thumbs = OrderedDict()

    @app.get("/api/pcthumb/{iid}")
    async def pcthumb(iid: int):
        if iid not in pc_thumbs:
            r = img_row(-abs(iid))

            def work():
                with imaging.Image.open(r["path"]) as im:
                    if im.width * im.height > imaging.MAX_PIXELS:
                        raise ValueError("too large")
                    im.draft("RGB", (840, 840))
                    return imaging.thumb_bytes(imaging.upright(im, flat=True)[0])
            try:
                pc_thumbs[iid] = await asyncio.to_thread(work)
            except Exception:
                raise HTTPException(404, "That picture cannot be shown.")
            while len(pc_thumbs) > 800:
                pc_thumbs.popitem(last=False)
        return Response(pc_thumbs[iid], media_type="image/webp", headers={"Cache-Control": "private, max-age=3600"})

    @app.post("/api/images/remove")
    async def remove(request: Request):
        ids = [i for i in ids_of(await body(request)) if i > 0]
        trash.mkdir(parents=True, exist_ok=True)
        done = []
        for iid in ids:
            r = store.image(iid)
            if not r or r["removed"]:
                continue
            if os.path.isfile(r["path"]):
                await asyncio.to_thread(shutil.move, r["path"], str(trash / f"{iid}{Path(r['path']).suffix}"))
            store.x("update images set removed=1 where id=?", (iid,))
            done.append(iid)
            live = eng.get(r["run_id"])
            if live:
                live.saved = max(0, live.saved - 1)
                live.changed()
        touched = {store.image(i)["run_id"] for i in done}
        for rid in touched:
            r = store.run(rid)
            if r:
                try:
                    await asyncio.to_thread(eng.write_manifest, r["folder"])
                except OSError as e:
                    eng.log(f"loupe.json not written: {e}")
        return {"removed": done}

    @app.post("/api/images/restore")
    async def restore(request: Request):
        ids = [i for i in ids_of(await body(request)) if i > 0]
        done = []
        for iid in ids:
            r = store.image(iid)
            if not r or not r["removed"]:
                continue
            src = trash / f"{iid}{Path(r['path']).suffix}"
            if not src.is_file():
                continue
            dest = _unique(r["path"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(shutil.move, str(src), str(dest))
            store.x("update images set removed=0, path=? where id=?", (str(dest), iid))
            done.append(iid)
            live = eng.get(r["run_id"])
            if live:
                live.saved += 1
                live.changed()
        for rid in {store.image(i)["run_id"] for i in done}:
            r = store.run(rid)
            if r:
                try:
                    await asyncio.to_thread(eng.write_manifest, r["folder"])
                except OSError as e:
                    eng.log(f"loupe.json not written: {e}")
        return {"restored": done}

    @app.post("/api/images/zip")
    async def zip_sel(request: Request):
        b = await body(request)
        ims = [store.image(i) if i > 0 else pc_row(i) for i in ids_of(b)]
        ims = [i for i in ims if i and not i["removed"]]
        return await zip_images(ims, b.get("name") or "selection")

    @app.post("/api/images/copy-files")
    async def copy_files(request: Request):
        """Puts the files themselves on the clipboard: paste them in a folder, a chat or a mail."""
        rows = [store.image(i) if i > 0 else pc_row(i) for i in ids_of(await body(request))]
        files = [r["path"] for r in rows if r and not r["removed"] and os.path.isfile(r["path"])]
        if not files:
            raise HTTPException(404, "The files are not there any more.")

        def work():
            fd, tmp = tempfile.mkstemp(suffix=".txt", prefix="loupe_files_")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write("\n".join(files))
            try:
                ps = "Set-Clipboard -LiteralPath (Get-Content -LiteralPath $env:LOUPE_LIST -Encoding UTF8)"
                p = subprocess.run(["powershell", "-NoProfile", "-STA", "-NonInteractive", "-Command", ps], env=dict(os.environ, LOUPE_LIST=tmp),
                                   capture_output=True, timeout=60, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
                if p.returncode or p.stderr.strip():
                    raise RuntimeError(p.stderr.decode(errors="ignore")[:200])
            finally:
                os.remove(tmp)
        try:
            await asyncio.to_thread(work)
        except Exception as e:
            raise HTTPException(500, f"Could not copy: {str(e)[:120]}")
        return {"count": len(files)}

    @app.post("/api/images/{iid}/reveal")
    async def reveal(iid: int):
        r = img_row(iid)
        if r["removed"] or not os.path.isfile(r["path"]):
            raise HTTPException(404, "The file is not there any more.")
        subprocess.Popen(f'explorer /select,"{os.path.normpath(r["path"])}"', creationflags=NO_WINDOW)
        return {"ok": True}

    @app.post("/api/reveal-file")
    async def reveal_file(request: Request):
        p = str((await body(request)).get("path") or "")
        # Only files Loupe wrote itself: zips and lists in Downloads.
        if not (os.path.dirname(os.path.normcase(p)) == os.path.normcase(str(DOWNLOADS)) and "(Loupe)" in p and p.endswith((".zip", ".csv")) and os.path.isfile(p)):
            raise HTTPException(400, "Not a file Loupe made")
        subprocess.Popen(f'explorer /select,"{os.path.normpath(p)}"', creationflags=NO_WINDOW)
        return {"ok": True}

    @app.post("/api/images/{iid}/copy")
    async def copy_image(iid: int):
        r = img_row(iid)
        if r["removed"] or not os.path.isfile(r["path"]):
            raise HTTPException(404, "The file is not there any more.")

        def work():
            fd, tmp = tempfile.mkstemp(suffix=".png", prefix="loupe_clip_")
            os.close(fd)
            try:
                rgb = imaging.decode(Path(r["path"]).read_bytes())[0]
                rgb.save(tmp, "PNG")
                env = dict(os.environ, LOUPE_IMG=tmp)
                ps = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
                      "$i=[System.Drawing.Image]::FromFile($env:LOUPE_IMG); [System.Windows.Forms.Clipboard]::SetImage($i); $i.Dispose()")
                p = subprocess.run(["powershell", "-NoProfile", "-STA", "-NonInteractive", "-Command", ps], env=env,
                                   capture_output=True, timeout=30, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
                if p.returncode:
                    raise RuntimeError(p.stderr.decode(errors="ignore")[:200])
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        try:
            await asyncio.to_thread(work)
        except Exception as e:
            raise HTTPException(500, f"Could not copy: {str(e)[:120]}")
        return {"ok": True}

    lib = {"n": -1, "ids": None, "embs": None}
    pcs = {"n": -1, "ids": [], "embs": None}

    def pc_matches(t, limit):
        w = getattr(ctx, "pcwords", None)
        if not w or not store.settings().get("pc_words"):
            return []
        if pcs["n"] != w.version:
            n = w.version
            rows = store.q("select l.rowid as id, l.path, p.emb from pcwords p join localfiles l on l.path=p.path where p.emb is not null")
            mine = {os.path.normcase(r["path"]) for r in store.q("select path from images")}  # also the removed ones
            rows = [r for r in rows if r["path"] not in mine]
            pcs.update(n=n, ids=[-r["id"] for r in rows], embs=np.stack([np.frombuffer(r["emb"], np.float32) for r in rows]) if rows else None)
        if pcs["embs"] is None:
            return []
        sims = (pcs["embs"] @ t.T).max(axis=1)
        return [(float(sims[k]), pcs["ids"][k]) for k in np.argsort(-sims)[:limit] if sims[k] >= 0.16]

    @app.get("/api/library")
    async def library(q: str = "", limit: int = 300):
        """Search everything Loupe ever saved by words, with the matching model."""
        q = re.sub(r"\s+", " ", q).strip()[:200]
        limit = max(1, min(1000, limit))
        if not q:
            rows = store.q("select id from images where removed=0 order by id desc limit ?", (limit,))
            return {"items": [store_row(r["id"]) for r in rows], "searched": False}
        if not ctx.clip or not ctx.clip.ready:
            raise HTTPException(409, "The matching model is still loading. Try again in a few seconds.")
        k = store.q("select count(*) as n, coalesce(max(id), 0) as m, coalesce(sum(removed), 0) as r, "
                    "coalesce(sum(emb is not null), 0) as e from images")[0]
        key = (k["n"], k["m"], k["r"], k["e"])  # any add, remove, restore or new embedding changes it
        if key != lib["n"]:
            def build():
                rows = store.q("select id, emb from images where removed=0 and emb is not null")
                return [r["id"] for r in rows], (np.stack([np.frombuffer(r["emb"], np.float32) for r in rows]) if rows else None)
            lib["ids"], lib["embs"] = await asyncio.to_thread(build)
            lib["n"] = key
        en = await eng.to_english(q)

        def find():
            t = []
            for w in readings(q, en):
                v = ctx.clip.text_emb([f"a photo of {w}", w, f"art of {w}"]).mean(axis=0)
                t.append(v / np.linalg.norm(v))
            t = np.stack(t)
            hits = pc_matches(t, limit)
            if lib["embs"] is not None:
                sims = (lib["embs"] @ t.T).max(axis=1)
                hits += [(float(sims[k]), lib["ids"][k]) for k in np.argsort(-sims)[:limit] if sims[k] >= 0.16]  # the topic floor of the judge
            hits.sort(key=lambda x: -x[0])
            items = []
            for s, iid in hits[:limit]:
                if s < hits[0][0] - 0.06:  # far behind the best one: something else
                    break
                row = store_row(iid)
                if row:
                    row["match"] = round(s, 3)
                    items.append(row)
            return items
        return {"items": await asyncio.to_thread(find), "searched": True, "english": en}

    def store_row(iid):
        r = store.image(iid) if iid > 0 else pc_row(iid)
        if not r or r["removed"]:
            return None
        r.pop("emb", None)
        return r

    # ------------------------------------------------------------ PC index and history
    @app.post("/api/index/rescan")
    async def rescan():
        if not ctx.index:
            raise HTTPException(400, "The PC check is off.")
        ctx.index.start(store.settings().get("pc_folders") or [])
        if getattr(ctx, "pcwords", None) and store.settings()["pc_words"]:
            ctx.pcwords.start()
        return dict(ctx.index.state)

    @app.post("/api/history/clear")
    async def clear_history():
        """Forgets removed images and forgotten runs, so they may be found again. Saved files are not touched."""
        store.x("delete from images where removed=1 or run_id in (select id from runs where state='hidden')")
        store.x("delete from runs where state='hidden'")
        return {"ok": True}

    @app.get("/api/logs")
    async def logs():
        return {"lines": list(eng.logs), "queue": list(eng.queue),
                "runs": [{"id": r.id, "state": r.state, "active": r.active, "saved": r.saved, "target": r.target} for r in eng.runs.values()]}

    @app.exception_handler(HTTPException)
    async def http_err(request, exc):
        return JSONResponse({"error": exc.detail if isinstance(exc.detail, str) else "Error"}, status_code=exc.status_code)

    return app
