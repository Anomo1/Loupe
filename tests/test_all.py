"""Offline tests: no network, no GPU model. Prints only failures and a total.

venv/Scripts/python tests/test_all.py
"""
import asyncio
import io
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="loupe_test_")
os.environ["LOUPE_DATA"] = os.path.join(TMP, "data")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# The network layer is replaced BEFORE anything is built: any real request fails the test.
from loupe import net as N  # noqa: E402

NETWORK_CALLS = []
ORIG_FETCH = N.Net.fetch_image


async def _no_net(self, url, *a, **k):
    NETWORK_CALLS.append(url)
    raise RuntimeError("network used in the offline test: " + url)
N.Net.get = _no_net
N.Net.post = _no_net
N.Net.fetch_image = _no_net
N.Net.get_plain = _no_net
N.Net.get_json_checked = _no_net

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from loupe import engine as E  # noqa: E402
from loupe import imaging  # noqa: E402
from loupe import sources as S  # noqa: E402
from loupe.ai import Judge  # noqa: E402
from loupe.localindex import LocalIndex  # noqa: E402
from loupe.store import Store  # noqa: E402

fails, n = [], 0


def check(ok, what):
    global n
    n += 1
    if not ok:
        fails.append(what)
        print("FAIL:", what)


# ---------------------------------------------------------------- pure helpers
check(E.url_key("https://i.pinimg.com/originals/ab/cd/ef/x.jpg") == E.url_key("https://i.pinimg.com/736x/ab/cd/ef/x.jpg"), "pinterest sizes share a key")
check(E.url_key("https://images.pexels.com/photos/1/a.jpg?w=3840") == E.url_key("https://images.pexels.com/photos/1/a.jpg?auto=compress"), "pexels params dropped")
check(E.url_key("https://x.com/img.php?id=5") != E.url_key("https://x.com/img.php?id=6"), "id query params kept")
check(E.url_key("https://x.com/a.jpg?w=100&id=5") == E.url_key("https://x.com/a.jpg?id=5&width=900"), "size params dropped, order ignored")
check(E.url_key("https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/F.jpg/2560px-F.jpg") == E.url_key("https://upload.wikimedia.org/wikipedia/commons/a/ab/F.jpg"), "wikimedia thumb = original")
check(E.url_key("https://64.media.tumblr.com/aa/bb/s640x960/cc.jpg") == E.url_key("https://64.media.tumblr.com/aa/bb/s2048x3072/cc.jpg"), "tumblr sizes share a key")
check(E.wikimedia_thumb("https://upload.wikimedia.org/wikipedia/commons/7/7f/A_b.jpg") == "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7f/A_b.jpg/3840px-A_b.jpg", "wikimedia thumb address")
check(E.url_key("https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ab/F.jpg/3840px-F.jpg?utm_source=x") == E.url_key("https://upload.wikimedia.org/wikipedia/commons/a/ab/F.jpg"), "the new Wikimedia addresses too")
for code, want in ((429, True), (503, True), (403, False), (200, False)):
    try:
        S._json(__import__("types").SimpleNamespace(status_code=code, json=lambda: {"detail": "throttled"}), "Openverse")
        said = False
    except S.SourceError as e:
        said = "too busy" in str(e)
    check(said == want, f"a busy site is not the same as no results ({code})")
check(E.wikimedia_thumb("https://example.com/a.jpg") is None, "no thumb for other sites")
check(E.safe_name('a<b>:"c"/d\\e|f?g*') == "a b c d e f g", "illegal characters removed")
check(E.safe_name("con") == "_con" and E.safe_name("") == "images", "reserved and empty names")
check(len(E.safe_name("x" * 500, 80)) == 80, "names are capped")
check(E.glob_escape("a[1]*?") == "a[[]1[]][*][?]", "glob escape")
check(E.orientation_ok(1920, 1080, "landscape") and not E.orientation_ok(1080, 1920, "landscape") and E.orientation_ok(0, 0, "square"), "orientation")
settings = {"safe": True}
for bad, why in [({"query": "x", "target": 0}, "target 0"), ({"query": "x", "target": 10001}, "target too big"), ({"query": "x", "target": "abc"}, "target text"),
                 ({"query": "", "target": 5}, "no words"), ({"query": "x", "target": 5, "sources": [], "sites": [], "pages": []}, "no sources")]:
    try:
        E.clean_opts(bad, settings)
        check(False, f"clean_opts accepts {why}")
    except ValueError:
        check(True, why)
o = E.clean_opts({"query": "  a   b ", "target": "7", "sites": ["https://www.ArtStation.com/x", "bad domain"], "pages": ["javascript:alert(1)", "https://x.com/b"],
                  "pos": ["3", "x"], "orientation": "weird", "types": ["exe", "png"]}, settings)
check(o["query"] == "a b" and o["target"] == 7 and o["sites"] == ["artstation.com"] and o["pages"] == ["https://x.com/b"], f"clean_opts cleans {o}")
check(o["pos"] == [3] and o["orientation"] == "any" and o["types"] == ["png"], "clean_opts lists")

# ---------------------------------------------------------------- network guard (no requests are made)
loop = asyncio.new_event_loop()


async def guard_cases():
    net = N.Net.__new__(N.Net)
    out = []
    for url in ["http://127.0.0.1/x.jpg", "http://localhost:8765/api/state", "http://10.0.0.5/a", "http://192.168.1.1/", "http://[::1]/", "file:///C:/x.jpg",
                "http://169.254.169.254/latest", "ftp://x.com/a"]:
        try:
            await N.Net.check(net, url)
            out.append(url)
        except N.Refused:
            pass
    return out
leaked = loop.run_until_complete(guard_cases())
check(not leaked, f"private or non-web addresses refused: {leaked}")

# ---------------------------------------------------------------- judge with a fake model (fixed vectors)


class FakeClip:
    """Text and image 'embeddings' are fixed unit vectors so the judge's rules can be checked exactly."""
    D = 8

    def __init__(self, table):
        self.table = table

    def text_emb(self, texts):
        out = []
        for t in texts:
            v = np.zeros(self.D, np.float32)
            for k, vec in self.table.items():
                if k in t:
                    v = np.asarray(vec, np.float32)
                    break
            else:
                v[7] = 1
            out.append(v / (np.linalg.norm(v) or 1))
        return np.stack(out)


def unit(*xs):
    v = np.asarray(xs + (0,) * (8 - len(xs)), np.float32)
    return v / np.linalg.norm(v)


fc = FakeClip({"page of text about": unit(0, 1), "article about": unit(0, 1), "screenshot of a website about": unit(0, 1), "logo that says": unit(0, 1),
               "forest": unit(1), "logo": unit(0, 0, 1)})
j = Judge(fc, "forest")
check(j.judge(unit(1, 0.1))[0], "on-topic image kept")
check(j.judge(unit(0.05, 0, 0, 1))[1] == "off_topic", "far image is off topic")
check(j.judge(unit(1, 3))[1] == "off_topic", "text page naming the query is off topic")
jp = Judge(fc, "forest", pos=[unit(1, 0, 0, 0, 1)])
check(not jp.judge(unit(0, 0, 0, 0, 1))[0], "examples never replace the word check")
check(jp.judge(unit(1, 0, 0, 0, 0.6))[0], "word match plus look-alike kept")
jn = Judge(fc, "forest", pos=[unit(1, 0, 0, 0, 1)], neg=[unit(1, 0, 0, 0, 0, 1)])
check(jn.judge(unit(1, 0, 0, 0, 0, 1))[1] in ("unlike_example", "off_topic"), "like a 'not this' example is refused")
j0 = Judge(fc, "", pos=[unit(0, 0, 0, 0, 1)])
check(j0.judge(unit(0, 0, 0, 0, 1))[0] and not j0.judge(unit(1))[0], "examples only, no words")

# ---------------------------------------------------------------- a full run offline with a fake source and fake downloads


def png(seed, size=(800, 600), noise=False):
    rng = np.random.default_rng(seed)
    im = Image.new("RGB", size, tuple(int(x) for x in rng.integers(0, 255, 3)))
    d = ImageDraw.Draw(im)
    for _ in range(12):
        x0, y0 = int(rng.integers(0, size[0] - 40)), int(rng.integers(0, size[1] - 40))
        d.rectangle([x0, y0, x0 + int(rng.integers(30, 300)), y0 + int(rng.integers(30, 300))], fill=tuple(int(x) for x in rng.integers(0, 255, 3)))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


BYTES = {}
for i in range(40):
    BYTES[f"http://fake.test/u{i}.png"] = png(i)
BYTES["http://fake.test/same-as-0.png"] = BYTES["http://fake.test/u0.png"]                      # exact copy
im1 = Image.open(io.BytesIO(BYTES["http://fake.test/u1.png"])).resize((700, 525))
b = io.BytesIO()
im1.save(b, "JPEG", quality=80)
BYTES["http://fake.test/resized-1.jpg"] = b.getvalue()                                            # near copy
BYTES["http://fake.test/tiny.png"] = png(99, (120, 90))                                           # too small
BYTES["http://fake.test/html.png"] = b"<html>not an image</html>"                                # not an image
BYTES["http://fake.test/u2.png?w=100"] = BYTES["http://fake.test/u2.png"]                          # same link, other size


async def fake_fetch(self, url, referer=None, max_bytes=N.MAX_BYTES):
    if url.startswith("http://broken"):
        raise N.Refused("HTTP 404")
    if url not in BYTES:
        raise N.Refused("HTTP 404")
    return BYTES[url], "image/png"
N.Net.fetch_image = fake_fetch

ORDER = ["http://fake.test/same-as-0.png", "http://fake.test/u0.png", "http://fake.test/resized-1.jpg", "http://fake.test/u1.png", "http://fake.test/tiny.png",
         "http://fake.test/html.png", "http://broken.test/x.png", "http://fake.test/u2.png", "http://fake.test/u2.png?w=100", "http://shutterstock.com/x.jpg"] + \
        [f"http://fake.test/u{i}.png" for i in range(3, 40)]


async def fake_source(net, q, opts):
    for k in range(0, len(ORDER), 10):
        yield [S.Candidate(url=u, source="fake") for u in ORDER[k:k + 10]]


async def broken_source(net, q, opts):
    raise S.SourceError("Fake site is down")
    yield []

S.SOURCES["fake"] = ("Fake", "Test", False, fake_source)
S.SOURCES["broken"] = ("Broken", "Test", False, broken_source)

store = Store()
OUT = os.path.join(TMP, "out")
PC = os.path.join(TMP, "pc")
os.makedirs(PC)
with open(os.path.join(PC, "already.png"), "wb") as f:
    f.write(BYTES["http://fake.test/u5.png"])                                                     # already on the PC
store.set_settings({"out_dir": OUT, "pc_folders": [PC], "workers": 1, "translate": False})
index = LocalIndex(store)
index.start([PC])
index._thread.join(30)
check(index.state["files"] == 1, f"PC index found the planted file ({index.state})")


def reset():
    """Forget earlier test runs completely: rows, saved files and their PC index entries."""
    store.x("delete from images")
    store.x("delete from localfiles where path not like ?", (os.path.normcase(PC) + "%",))
    index.load()
    shutil.rmtree(OUT, ignore_errors=True)


async def run_one(target, extra=None):
    eng = Engine(store, None, index)
    eng.bind(asyncio.get_running_loop(), watch=False)
    rid = await eng.start_run({"query": "test", "target": target, "sources": ["fake", "broken"], "min_w": 300, "min_h": 300, **(extra or {})})
    run = eng.get(rid)
    await asyncio.wait_for(run.task, 60)
    v = run.view()
    await eng.stop_all()
    return eng, rid, v

Engine = E.Engine
eng, rid, v = loop.run_until_complete(run_one(10))
L = v["ledger"]
check(v["state"] == "done" and v["saved"] == 10, f"run 1 saved exactly 10 ({v['state']}, {v['saved']})")
files = sorted(f for f in os.listdir(v["folder"]) if not f.endswith((".json", ".txt")))
check(len(files) == 10, f"10 files in the folder ({len(files)})")
check(os.path.isfile(os.path.join(v["folder"], "loupe.json")), "loupe.json written")
for bucket in ("dup_exact", "dup_near", "too_small", "not_image", "failed_download", "dup_link", "blocked", "dup_pc"):
    check(L.get(bucket, 0) >= 1, f"ledger has {bucket}: {L}")
src = {s["key"]: s for s in v["sources"]}
check(src["broken"]["status"] == "error" and "down" in src["broken"]["error"], f"broken source reports its error {src['broken']}")
check(len({f.rsplit(".", 1)[0][-3:] for f in files}) == 10, "every file has its own number")

eng2, rid2, v2 = loop.run_until_complete(run_one(5))
check(v2["saved"] == 5 and v2["ledger"].get("dup_history", 0) >= 10, f"run 2 skips what run 1 found ({v2['ledger']})")
sh1 = {imaging.sha256(open(os.path.join(v["folder"], f), "rb").read()) for f in files}
files2 = [f for f in os.listdir(v2["folder"]) if not f.endswith((".json", ".txt"))]
sh2 = {imaging.sha256(open(os.path.join(v2["folder"], f), "rb").read()) for f in files2}
check(len(sh2) == 15 and sh1 <= sh2, "same folder, no file overwritten, no duplicate bytes")

# the source runs dry: honest end
eng3, rid3, v3 = loop.run_until_complete(run_one(500))
check(v3["state"] == "exhausted" and v3["saved"] < 500 and "ran out" in v3["message"], f"runs out honestly ({v3['state']}: {v3['message']})")

# best mode keeps the top N and cleans staging
reset()
eng4, rid4, v4 = loop.run_until_complete(run_one(4, {"mode": "best"}))
check(v4["saved"] == 4 and v4["ledger"].get("ranked_out", 0) >= 1, f"best mode keeps 4 of more ({v4['ledger']})")
st = os.path.join(os.environ["LOUPE_DATA"], "staging")
check(not os.path.isdir(st) or not any(os.scandir(os.path.join(st, str(rid4)))) if os.path.isdir(os.path.join(st, str(rid4))) else True, "staging emptied")


# get more on a finished run
async def more():
    e = Engine(store, None, index)
    e.bind(asyncio.get_running_loop(), watch=False)
    v = await e.more(rid4, 3)
    await asyncio.wait_for(e.get(rid4).task, 60)
    out = e.get(rid4).view()
    await e.stop_all()
    return out
v5 = loop.run_until_complete(more())
check(v5["saved"] == 7 and v5["target"] == 7, f"get 3 more on a finished run ({v5['saved']}/{v5['target']})")

# ---------------------------------------------------------------- fixes from the reviews


class FakeResp:
    def __init__(self, status, headers=None, body=b""):
        self.status_code, self.headers, self.body = status, headers or {}, body

    async def aiter_content(self):
        yield self.body

    async def aclose(self):
        pass


class FakeSession:
    def __init__(self, chain):
        self.chain, self.calls = chain, []

    async def get(self, url, **kw):
        self.calls.append((url, kw.get("allow_redirects"), getattr(self, "curl_options", None)))
        return self.chain.pop(0)


async def redirect_case():
    net = N.Net.__new__(N.Net)
    net._hosts = {}
    net.pins = {}
    net.si = net.s = FakeSession([FakeResp(302, {"location": "http://127.0.0.1:8765/api/state"}), FakeResp(200, {}, b"secret")])
    try:
        await ORIG_FETCH(net, "http://93.184.216.34/a.jpg")
        return "fetched", net.s.calls, net.pins
    except N.Refused:
        return "refused", net.s.calls, net.pins
res, calls, pins = loop.run_until_complete(redirect_case())
check(res == "refused" and len(calls) == 1, f"redirect to a private address is refused before any request ({res}, {len(calls)} requests)")
check(calls and calls[0][1] is False, "redirects followed by hand")
check(pins == {"93.184.216.34:80": "93.184.216.34"}, f"only the checked public address is pinned, never the private hop ({pins})")

bomb = io.BytesIO()
Image.new("1", (9000, 8000)).save(bomb, "PNG")
try:
    imaging.decode(bomb.getvalue())
    check(False, "72 MP image refused")
except imaging.NotImage:
    check(True, "pixel bomb")


async def long_query():
    e = Engine(store, None, index)
    e.bind(asyncio.get_running_loop(), watch=False)
    rid = await e.start_run({"query": "q" * 190, "target": 3, "sources": ["fake"], "min_w": 300, "min_h": 300})
    await asyncio.wait_for(e.get(rid).task, 30)
    v = e.get(rid).view()
    await e.stop_all()
    return v
reset()
v6 = loop.run_until_complete(long_query())
names6 = [f for f in os.listdir(v6["folder"]) if not f.endswith((".json", ".txt"))]
check(v6["saved"] == 3 and len(names6) == 3, f"190-character words save 3 files without hanging ({v6['saved']}, {names6[:3]})")


async def two_runs_one_folder():
    e = Engine(store, None, index)
    e.bind(asyncio.get_running_loop(), watch=False)
    a = await e.start_run({"query": "same", "target": 6, "sources": ["fake"], "min_w": 300, "min_h": 300})
    b = await e.start_run({"query": "same", "target": 6, "sources": ["fake"], "min_w": 300, "min_h": 300})
    await asyncio.wait_for(asyncio.gather(e.get(a).task, e.get(b).task), 60)
    out = (e.get(a).view(), e.get(b).view())
    await e.stop_all()
    return out
reset()
va, vb = loop.run_until_complete(two_runs_one_folder())
files_ab = [f for f in os.listdir(va["folder"]) if not f.endswith((".json", ".txt"))]
shas_ab = {imaging.sha256(open(os.path.join(va["folder"], f), "rb").read()) for f in files_ab}
check(len(files_ab) == va["saved"] + vb["saved"] == len(shas_ab), f"two runs into one folder: no overwrite, no shared picture ({len(files_ab)} files, {va['saved']}+{vb['saved']}, {len(shas_ab)} unique)")


async def queued_runs():
    e = Engine(store, None, index)
    e.bind(asyncio.get_running_loop(), watch=False)
    ids = [await e.start_run({"query": q, "target": 2, "sources": ["fake"], "min_w": 300, "min_h": 300}, queue=True) for q in ("qa", "qb", "qc")]
    states0 = [e.get(i).state for i in ids]
    for _ in range(300):
        if all(e.get(i).state == "done" for i in ids):
            break
        await asyncio.sleep(0.1)
    out = (states0, [e.get(i).state for i in ids])
    await e.stop_all()
    return out
reset()
s0, s1 = loop.run_until_complete(queued_runs())
check(s0[1:] == ["queued", "queued"] and s1 == ["done", "done", "done"], f"queued searches run one after another ({s0} -> {s1})")


async def watch_case():
    e = Engine(store, None, index)
    e.bind(asyncio.get_running_loop(), watch=False)
    rid = await e.start_run({"query": "watched", "target": 2, "sources": ["fake"], "min_w": 300, "min_h": 300})
    await asyncio.wait_for(e.get(rid).task, 30)
    e.set_watch(rid, True, 2)
    none_yet = await e.watch_tick()
    started = await e.watch_tick(now=time.time() + E.WATCH_EVERY + 5)
    for _ in range(300):
        if not e.get(rid).active and e.get(rid).state != "queued":
            break
        await asyncio.sleep(0.1)
    out = (none_yet, started, e.get(rid).saved)
    await e.stop_all()
    return out
nw, st, sv = loop.run_until_complete(watch_case())
check(nw == [] and st and sv == 4, f"daily check adds new images only after a day ({nw}, {st}, {sv})")


FETCHED = []
_ff = N.Net.fetch_image


async def logged_fetch(self, url, referer=None, max_bytes=N.MAX_BYTES):
    FETCHED.append(url)
    return await _ff(self, url, referer, max_bytes)
N.Net.fetch_image = logged_fetch
# previews: a small copy of an image this run already has, and small copies of new images
small = {}
for i in (30, 31, 32):
    im = Image.open(io.BytesIO(BYTES[f"http://fake.test/u{i}.png"])).resize((400, 300))
    bb = io.BytesIO(); im.save(bb, "PNG"); small[i] = bb.getvalue()
    BYTES[f"http://fake.test/p{i}.png"] = small[i]


async def prev_source(net, q, opts):
    yield [S.Candidate(url="http://fake.test/u30.png", preview="http://fake.test/p30.png", source="prev"),
           S.Candidate(url="http://fake.test/u31.png", preview="http://fake.test/p31.png", source="prev"),
           S.Candidate(url="http://fake.test/orig-of-30-again.png", preview="http://fake.test/p30.png", source="prev")]
BYTES["http://fake.test/orig-of-30-again.png"] = BYTES["http://fake.test/u30.png"]
S.SOURCES["prev"] = ("Prev", "Test", False, prev_source)


async def prev_run(mode):
    e = Engine(store, None, index)
    e.bind(asyncio.get_running_loop(), watch=False)
    rid = await e.start_run({"query": "prev", "target": 5, "sources": ["prev"], "min_w": 300, "min_h": 300, "mode": mode})
    await asyncio.wait_for(e.get(rid).task, 30)
    v = e.get(rid).view()
    await e.stop_all()
    return v
reset()
FETCHED.clear()
vp = loop.run_until_complete(prev_run("fast"))
check(vp["saved"] == 2 and vp["ledger"].get("dup_near", 0) == 1, f"preview path keeps 2, drops the repeat at the preview ({vp['ledger']})")
check("http://fake.test/orig-of-30-again.png" not in FETCHED, f"a rejected preview never downloads its original ({FETCHED})")
reset()
FETCHED.clear()
vb = loop.run_until_complete(prev_run("best"))
check(vb["saved"] == 2 and FETCHED.count("http://fake.test/u30.png") == 1, f"best mode downloads originals only for kept previews ({vb['ledger']}, {FETCHED})")



# ---------------------------------------------------------------- review fixes of 0.2 (unit level)
from collections import Counter as _Counter  # noqa: E402
from types import SimpleNamespace as _NS  # noqa: E402

fw = FakeClip({"watermark": unit(0, 0, 0, 0, 0, 0, 1), "forest": unit(1)})
jw = Judge(fw, "forest", skip_wm=True)
check(jw.judge(unit(1, 0, 0, 0, 0, 0, 0.6))[1] == "watermarked", "a watermarked-looking image is skipped")
check(jw.judge(unit(1))[0], "a clean image passes the watermark check")
check(Judge(fw, "forest").judge(unit(1, 0, 0, 0, 0, 0, 0.6))[0], "watermark check off keeps it")

rgba = Image.new("RGBA", (40, 20), (255, 0, 0, 0))
bb = io.BytesIO(); rgba.save(bb, "PNG")
j1 = Image.open(io.BytesIO(imaging.convert(bb.getvalue(), "jpg"))).convert("RGB")
check(min(j1.getpixel((5, 5))) > 240, f"transparent pixels become white in JPEG, not black ({j1.getpixel((5, 5))})")
ex = Image.Exif(); ex[0x0112] = 6
bb = io.BytesIO(); Image.new("RGB", (40, 20), (9, 9, 9)).save(bb, "JPEG", exif=ex)
check(Image.open(io.BytesIO(imaging.convert(bb.getvalue(), "png"))).size == (20, 40), "save-as turns phone photos upright (EXIF)")
flat = imaging.square_crop(Image.new("RGB", (300, 100)), 64)
check(flat.size == (64, 64), "square crop of a flat picture uses the centre")
busy = Image.new("RGB", (300, 100))
busy.paste(Image.fromarray((np.random.default_rng(1).random((100, 70, 3)) * 255).astype("uint8")), (225, 0))
check(np.asarray(imaging.square_crop(busy, 64)).mean() > 40, "square crop goes to the busy part")

import loupe.server as _SV  # noqa: E402
check(_SV.csv_cell("=HYPERLINK(\"x\")").startswith("'") and _SV.csv_cell("+1") == "'+1" and _SV.csv_cell("forest") == "forest",
      "link list cells cannot run as spreadsheet formulas")


async def best_order():
    o = _NS(target=2, saved=0, save_error="", abort=False, finishing=False, lock=asyncio.Lock(), ledger=_Counter(),
            r_shas=set(), r_hashes=list(range(6)), r_embs=[], eng=_NS(store=_NS(settings=lambda: {"workers": 8})))
    o.staged = [{"c": _NS(url=f"u{k}"), "score": float(k), "pre": True, "ph": k} for k in range(6)]
    kept = []

    async def _get(url, c):  # the better the image, the slower its original
        await asyncio.sleep(0.02 * int(url[1:]))
        return {"sha": url, "ph": 0, "ext": "png"}, None

    async def _save(it, name):
        kept.append(name)
    o._get, o._filters, o._dup_outside = _get, (lambda info: None), (lambda sha, ph: None)
    o._dup_other_runs, o.out_ext, o._reserve = (lambda *a: False), (lambda info: "png"), (lambda ext, c, info: c.url)
    o._fail_save, o._save_shielded, o.changed = (lambda e: None), _save, (lambda: None)
    await E.Run._finish_best(o)
    return kept, sorted(o.r_hashes)
bk, bh = loop.run_until_complete(best_order())
check(bk == ["u5", "u4"], f"Best mode keeps the top scores, not the fastest downloads ({bk})")
check(bh == [4, 5], f"ranked-out previews stop counting as found ({bh})")

_me = _NS(eng=_NS(runs={1: _NS(active=False, r_shas={"x"}, r_hashes=[], r_embs=[])}), near=6)
check(E.Run._dup_other_runs(_me, "x", 0, None), "a run that finished while this one worked still blocks its saved pictures")
# ---------------------------------------------------------------- image boards (offline, fake answers)
DAN = [{"id": 1, "file_url": "https://b.test/a.jpg", "large_file_url": "https://b.test/s.jpg", "image_width": 900, "image_height": 600,
        "file_ext": "jpg", "tag_string_artist": "ann", "tag_string_general": "sky", "tag_string_meta": ""},
       {"id": 2, "file_url": "https://b.test/v.mp4", "image_width": 9, "image_height": 9, "file_ext": "mp4"}]
MOE = [{"id": 3, "file_url": "https://m.test/b.png", "sample_url": "https://m.test/b_s.jpg", "jpeg_url": "x", "width": 800,
        "height": 500, "author": "bo", "tags": "sea"}]
GEL = [{"id": 4, "directory": "12", "image": "c.jpg", "width": 700, "height": 700, "owner": "cy", "tags": "tree ai-generated",
        "preview_url": "p"}]
check([S.board_engine_of(x) for x in (DAN, MOE, GEL, [{"a": 1}], [])] == ["danbooru", "moebooru", "gelbooru", None, None],
      "board engines are told apart by their fields")
c1 = S.board_candidate("danbooru", "https://b.test", "board:b.test", DAN[0])
check(c1 and c1.width == 900 and c1.preview == "https://b.test/s.jpg" and c1.page == "https://b.test/posts/1", "Danbooru post read")
check(S.board_candidate("danbooru", "https://b.test", "k", DAN[1]) is None, "board videos skipped")
c3 = S.board_candidate("gelbooru", "https://g.test", "k", GEL[0])
check(c3 and c3.url == "https://g.test/images/12/c.jpg" and c3.ai, "Gelbooru 0.2 address built, AI tag seen")
check(S.board_rows({"post": GEL}) == GEL and S.board_rows("x") is None, "board answers unwrapped")


class FakeBoardNet:
    def __init__(self):
        self.urls = []

    async def get_json_checked(self, url):
        self.urls.append(url)
        if "/posts.json" in url:
            return DAN if "page=1" in url else []
        raise RuntimeError("404")


async def board_pages():
    fn = S.board_source("https://www.B.test/x")[1]
    fb = FakeBoardNet()
    return [p async for p in fn(fb, "blue sky", {"safe": True})], fb.urls
bp, bu = loop.run_until_complete(board_pages())
check(len(bp) == 1 and len(bp[0]) == 1 and any("rating%3Ageneral+blue_sky" in u for u in bu),
      f"a named board is detected and searched with the safe rating ({[len(p) for p in bp]}, {bu[-2:]})")
bo = E.clean_opts({"query": "x", "target": 5, "sources": [], "boards": ["https://tbib.org/x", "127.0.0.1", "tbib.org", "nodot", "konachan.net"]}, {})
check(bo["boards"] == ["tbib.org", "konachan.net"], f"board addresses cleaned ({bo['boards']})")
bf = E.clean_opts({"query": "x", "target": 5, "sources": ["pexels"], "boards": ["tbib.org"], "free_only": True}, {})
check(bf["boards"] == [], "free-to-use only leaves boards out")

# ---------------------------------------------------------------- server: token, host, validation, remove and undo
from types import SimpleNamespace  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from loupe.server import create_app  # noqa: E402

ctx = SimpleNamespace(store=store, engine=Engine(store, None, index), clip=None, index=index, searx=None, token="tok", port=8765, pick_folder=None)
app = create_app(ctx)
ridS = store.q("select run_id from images where removed=0 order by id desc limit 1")[0]["run_id"]  # a run whose images still exist
with TestClient(app, base_url="http://127.0.0.1:8765") as c:
    check(c.get("/api/state").status_code == 403, "no token refused")
    check(c.get("/api/state", headers={"X-Loupe-Token": "wrong"}).status_code == 403, "wrong token refused")
    check(c.get("/api/state", headers={"X-Loupe-Token": "tok", "Host": "evil.example:8765"}).status_code == 403, "wrong Host refused (DNS rebinding)")
    H = {"X-Loupe-Token": "tok"}
    r = c.get("/api/state", headers=H)
    check(r.status_code == 200 and "fake" in [s["key"] for s in r.json()["sources"]], "state with token")
    check(c.get("/").status_code == 403 and c.get("/?t=tok").status_code == 200, "page needs the token")
    check("Content-Security-Policy" in c.get("/?t=tok").headers, "page has a CSP")
    check(c.get("/ui/../store.py").status_code == 404 and c.get("/ui/app.js").status_code == 200, "static files only from ui/")
    check(c.post("/api/settings", headers=H, json={"name_template": "x"}).status_code == 400, "template without {n} refused")
    check(c.post("/api/settings", headers=H, json={"out_dir": "relative"}).status_code == 400, "relative folder refused")
    check(c.post("/api/settings", headers=H, json={"workers": 99}).json()["workers"] == 64, "workers capped")
    check(c.post("/api/runs", headers=H, json={"query": "", "target": 5}).status_code == 400, "empty run refused")
    check(c.get("/api/proxy?u=http://127.0.0.1:8765/api/state", headers=H).status_code in (400, 502), "proxy refuses local addresses")
    ims = store.images(ridS)
    sh4 = {i["sha"] for i in store.q("select sha from images where run_id=?", (ridS,))}
    iid = ims[0]["id"]
    p0 = ims[0]["path"]
    r = c.post("/api/images/remove", headers=H, json={"ids": [iid]})
    check(r.json()["removed"] == [iid] and not os.path.exists(p0), "remove moves the file out")
    check(c.get(f"/api/img/{iid}?t=tok").status_code == 200, "removed image still viewable until closed")
    r = c.post("/api/images/restore", headers=H, json={"ids": [iid]})
    check(r.json()["restored"] == [iid] and os.path.exists(p0), "undo puts the file back")
    check(c.get("/api/runs/999999", headers=H).status_code == 404, "unknown run 404")
    r = c.post(f"/api/runs/{ridS}/forget", headers=H)
    check(ridS not in [x["id"] for x in c.get("/api/runs", headers=H).json()], "forgotten run hidden")
    check(sh4 and store.history(None)["shas"] >= sh4, "forgotten run still counts as history")
    # removing images lowers the live count, so "continue" refills them
    live_eng = ctx.engine

    async def mk():
        live_eng.bind(asyncio.get_running_loop(), watch=False)
        r = await live_eng.start_run({"query": "refill", "target": 4, "sources": ["fake"], "min_w": 300, "min_h": 300})
        await asyncio.wait_for(live_eng.get(r).task, 30)
        return r
    reset()
    rr = c.portal.call(mk)
    two = [i["id"] for i in store.images(rr)][:2]
    c.post("/api/images/remove", headers=H, json={"ids": two})
    check(live_eng.get(rr).saved == 2, f"remove lowers the live count ({live_eng.get(rr).saved})")
    c.post(f"/api/runs/{rr}/continue", headers=H)

    async def wait_run():
        await asyncio.wait_for(live_eng.get(rr).task, 30)
    c.portal.call(wait_run)
    check(len(store.images(rr)) == 4, f"continue refills removed images ({len(store.images(rr))})")
    import loupe.server as SV
    SV.DOWNLOADS = Path(TMP) / "Downloads"
    r = c.post(f"/api/runs/{rr}/export", headers=H, json={"size": 512, "trigger": "trig", "repeats": 5})
    check(r.status_code == 200 and r.json()["count"] >= 1, f"training set export ({r.status_code} {r.text[:120]})")
    if r.status_code == 200:
        import zipfile as ZF
        with ZF.ZipFile(r.json()["path"]) as z:
            names = z.namelist()
            first = [x for x in names if x.endswith(".png")][0]
            cap = z.read(first[:-4] + ".txt").decode()
            sz = Image.open(io.BytesIO(z.read(first))).size
        check(names and all(x.startswith("5_trig/") or x == "README.txt" for x in names), f"kohya folder layout ({names[:3]})")
        check(sz == (512, 512) and cap.startswith("trig, "), f"square 512 crops with captions ({sz}, {cap!r})")
    check(c.post(f"/api/runs/{rr}/export", headers=H, json={"size": 999}).status_code == 400, "odd export size refused")
    r = c.post(f"/api/runs/{rr}/links", headers=H)
    check(r.status_code == 200 and open(r.json()["path"], encoding="utf-8-sig").read().startswith("file,image_url"), "link list CSV")
    r = c.get("/api/library", headers=H)
    check(r.status_code == 200 and len(r.json()["items"]) >= 1 and not r.json()["searched"], "your images lists saved images")
    check(c.get("/api/library?q=dog", headers=H).status_code == 409, "word search waits for the model")
    check(c.post("/api/settings", headers=H, json={"save_format": "bmp"}).status_code == 400, "unknown save format refused")
    r = c.post("/api/runs", headers=H, json={"queries": ["", "  "], "target": 2, "sources": ["fake"]})
    check(r.status_code == 400, "several searches that are all empty are refused")
    big = c.post("/api/refs/upload", headers={**H, "Content-Type": "application/octet-stream"}, content=b"not an image")
    check(big.status_code == 400, "upload of a non-image refused")
    # a search left in line when Loupe closed can be taken out, and comes back as interrupted
    store.update_run(rr, state="queued")
    check(live_eng.unqueue(rr) and store.run(rr)["state"] == "stopped", "a stored queued search can be taken out")
    store.update_run(rr, state="queued")
    store.mark_interrupted()
    check(store.run(rr)["state"] == "interrupted", "queued searches become interrupted after a restart")
    store.update_run(rr, state="done")
    # library cache: remove one image and give another its embedding, the count stays the same
    import numpy as _np
    ctx.clip = SimpleNamespace(ready=True, text_emb=lambda ts: _np.stack([unit(1)] * len(ts)))
    L = [i["id"] for i in store.images(rr)]
    store.x("update images set emb=? where id=?", (unit(1).tobytes(), L[0]))
    store.x("update images set emb=? where id=?", (unit(1).tobytes(), L[1]))
    a1 = {i["id"] for i in c.get("/api/library?q=forest", headers=H).json()["items"]}
    c.post("/api/images/remove", headers=H, json={"ids": [L[0]]})
    store.x("update images set emb=? where id=?", (unit(1).tobytes(), L[2]))
    a2 = {i["id"] for i in c.get("/api/library?q=forest", headers=H).json()["items"]}
    check(a1 == {L[0], L[1]} and a2 == {L[1], L[2]}, f"library search sees changes with the same count ({a1} -> {a2})")
    ctx.clip = None

# ---------------------------------------------------------------- 0.4: words in every language
from loupe import ai as AI, english as EN, pages as PG, tokens as TK  # noqa: E402

check([EN.language(t, "en") for t in ("猫と月", "红色汽车", "красная машина", "червоний їжак", "سيارة", "coche rojo")] == ["ja", "zh-CN", "ru", "uk", "ar", "autodetect"], "language read from the letters")
check(EN.language("coche rojo", "es-MX") == "es" and EN.language("coche rojo", "ru") == "autodetect", "otherwise the language Loupe is shown in")
check(EN.readings("猫", "cat") == ["cat"] and EN.readings("gato", "cat") == ["gato", "cat"] and EN.readings("cat", "") == ["cat"], "which wordings are tried")
check([EN.clean("gato", a) for a in ("cat.", "gato", "<b>a cat</b>", "MYMEMORY WARNING: YOU USED ALL", "猫猫猫", None)] == ["cat", "", "a cat", "", "", ""], "no use for warnings and echoes")


class FakeNet:
    def __init__(self, answer):
        self.answer, self.asked = answer, []

    async def get(self, url, **k):
        self.asked.append(k.get("params"))
        if isinstance(self.answer, Exception):
            raise self.answer
        return SimpleNamespace(json=lambda: self.answer)
store.set_settings({"translate": True})
fn = FakeNet({"responseStatus": 200, "responseData": {"translatedText": "Rainy Tokyo street"}})
ask = lambda net, t: loop.run_until_complete(EN.english(net, store, t, "en"))  # noqa: E731
check(ask(fn, "雨の東京") == "Rainy Tokyo street" and ask(fn, "雨の東京") == "Rainy Tokyo street" and len(fn.asked) == 1, "translated once, then remembered")
check(set(fn.asked[0]) == {"q", "langpair"}, "only the words are sent")
echo = FakeNet({"responseStatus": 200, "responseData": {"translatedText": "고양이"}, "matches": [{"translation": "고양이"}, {"translation": "Kitties"}]})
check(ask(echo, "고양이") == "Kitties", "an echo gives way to the next answer")
over = FakeNet({"responseStatus": 429, "responseData": {"translatedText": "MYMEMORY WARNING"}})
check(ask(over, "山") == "" and ask(over, "山") == "" and len(over.asked) == 2, "a used up day is not remembered as an answer")
check(ask(FakeNet(OSError("offline")), "川") == "", "no line: the search goes on with the words as they are")
store.set_settings({"translate": False})
quiet = FakeNet({"responseStatus": 200, "responseData": {"translatedText": "x"}})
check(ask(quiet, "海") == "" and not quiet.asked, "switched off: nothing is sent")
fj = FakeClip({"cat": unit(1), "猫": unit(0, 0, 0, 0, 1)})
check(Judge(fj, "猫", english="cat").judge(unit(1))[0] and not Judge(fj, "猫").judge(unit(1))[0], "the English reading makes the judge see it")

known_words = SimpleNamespace(_word=lambda w: [1] if w in ("red", "car") else [1, 2])
store.set_settings({"translate": True})
q1, q2 = FakeNet({"responseStatus": 200, "responseData": {"translatedText": "red car"}}), FakeNet({"responseStatus": 200, "responseData": {"translatedText": "red car"}})
check(loop.run_until_complete(EN.english(q1, store, "red car", "en", tokens=known_words)) == "" and not q1.asked, "words the model knows never leave the PC")
check(loop.run_until_complete(EN.english(q2, store, "coche rojo", "en", tokens=known_words)) == "red car", "words it does not know are translated")
q3 = FakeNet({"responseStatus": "403", "responseDetails": "PLEASE SELECT TWO DISTINCT LANGUAGES"})
check(loop.run_until_complete(EN.english(q3, store, "red car", "de", tokens=known_words)) == "" and q3.asked[0]["langpair"] == "autodetect|en", "English words on a German Windows stay as they are")
loop.run_until_complete(EN.english(q3, store, "rotes haus", "de", tokens=known_words))
check(q3.asked[1]["langpair"] == "de|en", "German words are read as German")
store.set_settings({"translate": False})


class Answer:
    status_code = 200

    def __init__(self, to=""):
        self.headers = {"location": to, "content-type": "image/png"}
        self.status_code = 302 if to else 200

    async def aiter_content(self):
        yield b"x"

    async def aclose(self):
        pass


async def referers():
    sent = []
    net = N.Net.__new__(N.Net)
    net._hosts = {}

    async def get(url, headers=None, **k):
        sent.append((url, headers.get("Referer")))
        return Answer("https://cdn.other.example/b.png" if url.endswith("a.png") else "")

    async def fine(url):
        return None
    net.si, net.check, net._sem = SimpleNamespace(get=get), fine, lambda h: asyncio.Semaphore(1)
    await ORIG_FETCH(net, "https://site.example/a.png", "https://site.example/album?key=SECRET")
    return sent
check([r for _, r in loop.run_until_complete(referers())] == ["https://site.example/album?key=SECRET", "https://site.example/"], "another site never hears the address of the page")

# ---------------------------------------------------------------- 0.4: pictures of any page
HTML = """<html><head><title>My  page</title><meta property="og:image" content="/cover.jpg"><link rel="next" href="?page=2"></head><body>
<a href="big/one.jpg"><img src="small/one.jpg" alt="One"></a><img srcset="a-300.jpg 300w, a-1200.jpg 1200w" src="a-300.jpg" alt="A">
<img src="data:image/gif;base64,R0" data-src="lazy.webp"><img src="clip.mp4"><div style="background-image:url('bg.png')"></div>
<script>var x={"u":"https:\\/\\/cdn.example.com\\/deep.jpg?w=1\\u0026h=2"}</script></body></html>"""
got, title, nxt = PG.pictures(HTML, "https://site.example/p/")
urls = [g["url"] for g in got]
check(title == "My page" and nxt == "https://site.example/p/?page=2", f"title and next page ({title!r}, {nxt})")
check(set(urls) == {"https://site.example/cover.jpg", "https://site.example/p/big/one.jpg", "https://site.example/p/a-1200.jpg", "https://site.example/p/lazy.webp", "https://site.example/p/bg.png",
                    "https://cdn.example.com/deep.jpg?w=1&h=2"}, f"the big ones, once each ({urls})")
t0 = time.time()
many = PG.pictures("".join(f'<img src="/{i}.jpg" alt="a">' for i in range(60000)), "https://s.example/")[0]
check(len(many) == 20000, f"a page without end is cut off ({len(many)}, {time.time() - t0:.1f} s)")
check(PG.biggest("a.jpg 1x, b.jpg 2x") == "b.jpg" and PG.biggest("") == "" and PG.biggest("x,y.jpg 10w, z.jpg 5w") == "x,y.jpg", "largest of a srcset")
SITE = {"https://s.example/1": ('<img src="/a.jpg"><a rel="next" href="/2">n</a>', "text/html"), "https://s.example/2": ('<img src="/b.jpg"><a rel="next" href="https://other.example/3">n</a>', "text/html"),
        "https://s.example/loop": ('<img src="/c.jpg"><a rel="next" href="/loop">n</a>', "text/html"), "https://s.example/x.jpg": ("", "image/jpeg")}


class PageNet:
    async def fetch_image(self, url, referer=None, max_bytes=0, accept=None, landed=None):
        landed.append(url)
        return SITE[url][0].encode(), SITE[url][1]


async def read_all(u):
    return [c for page in [p async for p in PG.read(PageNet(), u, lambda *a: a[0])] for c in page]
check(loop.run_until_complete(read_all("https://s.example/1")) == ["https://s.example/a.jpg", "https://s.example/b.jpg"], "follows the next page, not to another site")
check(loop.run_until_complete(read_all("https://s.example/loop")) == ["https://s.example/c.jpg"], "a page that is its own next page ends")
check(loop.run_until_complete(read_all("https://s.example/x.jpg")) == ["https://s.example/x.jpg"], "the address of one picture")

o = E.clean_opts({"query": "https://x.com/board", "all": True, "sources": ["fake"]}, settings)
check(o["all"] and o["pages"] == ["https://x.com/board"] and not o["query"] and not o["sources"], f"an address instead of words takes that page ({o['pages']}, {o['sources']})")


async def fake_gallery(net, url, opts):
    yield [S.Candidate(url=f"http://fake.test/u{i}.png", source="page", page=url) for i in range(10, 16)] + [
        S.Candidate(url="http://fake.test/gone.png", source="page", page=url, extra={"fallback": "http://fake.test/u20.png"}),
        S.Candidate(url="http://hiccup.test/a.png", source="page", page=url)]
S.gallery = fake_gallery
TRIES = []
_f2 = N.Net.fetch_image


async def hiccup(self, url, referer=None, max_bytes=N.MAX_BYTES):
    if "hiccup" in url:
        TRIES.append(url)
        if len(TRIES) == 1:
            raise N.Refused("HTTP 503")
        return BYTES["http://fake.test/u21.png"], "image/png"
    return await _f2(self, url, referer, max_bytes)
N.Net.fetch_image = hiccup
_check = N.Net.check


async def known(self, url):  # these addresses do not exist, so there is nothing to look up
    return None
N.Net.check = known
reset()
_, ridP, vp = loop.run_until_complete(run_one(5, {"query": "https://fake.test/board", "all": True, "sources": []}))
check(vp["state"] == "done" and vp["saved"] == 8 and vp["message"] == "Saved all 8 images of this page.", f"all of a page, more than the number asked ({vp['saved']}, {vp['message']})")
check(len(TRIES) == 2, "a hiccup of the site gets a second try")
check("fake.test" in vp["label"], f"a page is called by its address in the list ({vp['label']})")
N.Net.fetch_image, N.Net.check = _f2, _check

# ---------------------------------------------------------------- 0.4: the model download: goes on, checks, second address
import hashlib  # noqa: E402
import http.server  # noqa: E402
import threading  # noqa: E402

DATA_F, ASKED = os.urandom(900_000), []


class Host(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ASKED.append((self.path, self.headers.get("Range")))
        k = int((self.headers.get("Range") or "bytes=0-")[6:-1])
        if self.path.startswith("/dead/"):
            self.send_error(503)
            return
        part = DATA_F[k:] if not self.path.startswith("/bad/") else bytes(len(DATA_F) - k)
        if self.path.startswith("/cut/") and k == 0:
            part = part[:400_000]
        self.send_response(206 if k else 200)
        self.end_headers()
        self.wfile.write(part)

    def log_message(self, *a):
        pass
web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Host)
threading.Thread(target=web.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{web.server_port}"
keep = AI.FILES, AI.LOCAL, AI.TOTAL, AI.time.sleep, AI.urllib.request.urlopen
AI.FILES, AI.TOTAL = {"onnx/m.bin": (len(DATA_F), hashlib.sha256(DATA_F).hexdigest())}, len(DATA_F)
AI.time = SimpleNamespace(sleep=lambda s: None, monotonic=time.monotonic)
AI.print = lambda *a, **k: None


def fetch(hosts, name):
    AI.LOCAL = Path(TMP) / name
    ASKED.clear()
    seen = []
    try:
        ok = AI.fetch_model(lambda d, t: seen.append(d), hosts=[f"{base}/{h}/" for h in hosts], tries=4)
    except Exception as e:
        ok = type(e).__name__
    return ok, not AI.missing(), seen
ok, whole, seen = fetch(["cut"], "m1")
check(ok is True and whole and ASKED[1][1] == "bytes=400000-" and seen[-1] == len(DATA_F), f"a cut download goes on where it stopped ({ASKED})")
ok, whole, _ = fetch(["dead", "ok"], "m2")
check(ok is True and whole and len(ASKED) == 2, f"the second address takes over ({ASKED})")
ok, whole, _ = fetch(["bad"], "m3")
check(ok == "ValueError" and not whole and not list((Path(TMP) / "m3").rglob("m.bin")), f"a wrong file is never used ({ok})")
ok, whole, _ = fetch(["bad", "ok"], "m4")
check(ok is True and whole, "after a damaged file the other address is asked")
AI.FILES, AI.LOCAL, AI.TOTAL, AI.time = keep[0], keep[1], keep[2], time
del AI.print
web.shutdown()
web.server_close()

# ---------------------------------------------------------------- 0.4: finding PC pictures by describing them
from loupe.localindex import PcWords  # noqa: E402

pcs = SimpleNamespace(ready=True, status="ready", image_emb=lambda ims: np.stack([unit(1)] * len(ims)), text_emb=lambda ts: np.stack([unit(1)] * len(ts)))
with open(os.path.join(PC, "broken.png"), "wb") as f:
    f.write(b"no picture")
pw = PcWords(store, pcs, index)
pw.start()
pw._thread.join(30) if pw._thread else None
rows = store.q("select path, w, emb from pcwords")
check(pw.state["status"] == "ready" and [r["w"] for r in rows if r["emb"] and "already" in r["path"]] == [800] and [r["emb"] for r in rows if "broken" in r["path"]] in ([], [None]), f"the PC pictures are read once ({pw.state}, {len(rows)})")
ctx.clip, ctx.pcwords = pcs, pw


def finish():
    t1 = time.time()
    while pw._thread and time.time() - t1 < 30:
        time.sleep(.02)
slow = threading.Event()
quick, pcs.image_emb = pcs.image_emb, lambda ims: (slow.wait(20), np.stack([unit(1)] * len(ims)))[1]
store.x("delete from pcwords")
pw.start()
time.sleep(.3)
with open(os.path.join(PC, "later.png"), "wb") as f:
    f.write(png(4242))
index.start([PC])
index._thread.join(30)
pw.start()  # while it is still reading
slow.set()
finish()
pcs.image_emb = quick
check(any("later" in r["path"] and r["emb"] for r in store.q("select path, emb from pcwords")), "a folder that is added while it reads is read too")
slow.clear()
store.x("delete from pcwords")
pw.start(); pw.stop(); pw.start(); finish()
check(pw.state["status"] == "ready" and store.q("select count(*) as n from pcwords")[0]["n"] > 1, f"off and on again goes on ({pw.state})")
os.remove(os.path.join(PC, "later.png"))
store.set_settings({"pc_words": True})
with TestClient(app, base_url="http://127.0.0.1:8765") as c:
    r = c.get("/api/library?q=forest", headers=H).json()
    mine = [i for i in r["items"] if i["id"] < 0]
    check(len(mine) == 1, f"a PC picture is found by its words ({len(mine)})")
    pid = mine[0]["id"] if mine else -1
    check(c.get(f"/api/pcthumb/{-pid}?t=tok").status_code == 200, "its small picture")
    before = os.listdir(PC)
    r = c.post("/api/images/remove", headers=H, json={"ids": [pid]})
    check(os.listdir(PC) == before, f"a picture of the PC can never be removed ({r.status_code})")
    # settings
    good = c.post("/api/settings", headers=H, json={"lang": "ja", "translate": False, "updates": False}).json()
    check(good["lang"] == "ja" and good["translate"] is False, "language and translation are kept")
    page = c.get("/?t=tok").text
    check('lang="ja"' in page, "the page is in that language")
    check(c.post("/api/settings", headers=H, json={"signin": os.path.join(TMP, "none.txt")}).status_code == 400, "a cookies file that is not there is refused")
    check(c.post("/api/settings", headers=H, json={"signin": "firefox"}).json()["signin"] == "firefox", "the sign-in of Firefox")
    c.post("/api/settings", headers=H, json={"lang": "", "signin": ""})
    check(c.post("/api/images/copy-files", headers=H, json={"ids": [999999]}).status_code == 404, "copy of files that are gone")
check(S.signin_args("firefox") == ["--cookies-from-browser", "firefox"] and S.signin_args("") == [] and S.signin_args(r"C:\nowhere.txt") == [], "sign-in arguments")

# ---------------------------------------------------------------- 0.4: the languages of the window
UI = Path(__file__).resolve().parent.parent / "loupe" / "ui"
lines = [x for x in (UI / "lang.js").read_text(encoding="utf-8").split("String.raw`")[1].split("`;")[0].splitlines() if x]
odd = [x[:50] for x in lines if x.count("\u00a6") != 8 or any(not p.strip() for p in x.split("\u00a6"))]
check(len(lines) > 380 and not odd, f"every text has nine languages ({odd[:3]})")
check(len({x.split(chr(0xa6))[0] for x in lines}) == len(lines), "no text twice")

# ---------------------------------------------------------------- 0.4: a list made by 0.3 opens
import sqlite3  # noqa: E402

OLD = """create table runs(id integer primary key, query text, opts text, folder text, state text, target int, created real, finished real, ledger text, sources text);
create table images(id integer primary key, run_id int, path text, sha text, phash int, w int, h int, bytes int, source text, url text, ukey text, page text, title text, license text, author text,
  score real, emb blob, created real, removed int default 0);
create table localfiles(path text primary key, size int, mtime real, sha text, phash int);
create table settings(k text primary key, v text);
insert into runs(id, query, opts, folder, state, target, created, ledger, sources) values(1, 'old words', '{"query": "old words"}', 'C:/x', 'running', 5, 1, '{}', '[]');
insert into images(run_id, path, sha) values(1, 'C:/x/1.jpg', 'abc');
insert into settings values('workers', '12');"""
oldf = os.path.join(TMP, "old.db")
db = sqlite3.connect(oldf)
db.executescript(OLD)
db.close()
so = Store(oldf)
so.mark_interrupted()
check(so.run(1)["state"] == "interrupted" and so.settings()["workers"] == 12 and so.settings()["translate"] is True and "abc" in so.history(None)["shas"], "searches, settings and history of 0.3 are still there")
so.db.close()



from loupe.ai import Clip as RealClip  # noqa: E402
real = RealClip()
check(real._lock is real._tlock, "words and pictures never use the graphics card at the same moment")


async def first_news():
    class Page:
        async def is_disconnected(self):
            return False
    r = await next(x for x in app.routes if getattr(x, "path", "") == "/api/events").endpoint(Page())
    out = [await r.body_iterator.__anext__() for _ in range(5)]
    await r.body_iterator.aclose()
    return "".join(out)
got = asyncio.run(first_news())
check(all(f"event: {x}\n" in got for x in ("clip", "pcwords", "index", "searxng")), f"a page that starts to listen hears how things are now ({got[:200]})")

check(not NETWORK_CALLS, f"no network calls: {NETWORK_CALLS[:3]}")
loop.close()
store.db.close()  # Windows keeps an open database file, which left a loupe_test_ folder behind on every run
shutil.rmtree(TMP, ignore_errors=True)
check(not os.path.exists(TMP), f"test folder removed ({TMP})")
print(f"{n - len(fails)} of {n} passed")
sys.exit(1 if fails else 0)
