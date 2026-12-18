"""Live check of every source: two pages and two downloads each. Prints one line per source. Needs internet."""
import asyncio, sys, time, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from loupe import sources as S
from loupe.net import Net

Q = sys.argv[1] if len(sys.argv) > 1 else "cyberpunk city night"


async def one(net, key, fn):
    t = time.time()
    pages, n, ok, err = 0, 0, 0, ""
    first = []
    try:
        gen = fn(net, Q, {"safe": True})
        async for page in gen:
            pages += 1
            n += len(page)
            first = first or page
            if pages >= 2:
                break
        pv_ok = pv_n = 0
        for c in first[:2]:
            try:
                b, ct = await net.fetch_image(c.url, c.referer)
                ok += 1 if len(b) > 2000 else 0
            except Exception as e:
                err = f"dl {type(e).__name__} {str(e)[:60]}"
            if c.preview:
                pv_n += 1
                try:
                    b, ct = await net.fetch_image(c.preview, c.referer)
                    pv_ok += 1 if len(b) > 1000 else 0
                except Exception as e:
                    err += f" preview {type(e).__name__} {str(e)[:40]}"
        if pv_n:
            err = f"previews {pv_ok}/{pv_n} " + err
    except Exception as e:
        err = f"{type(e).__name__} {str(e)[:100]}"
    return f"{key:12} {time.time()-t:5.1f}s pages={pages} cands={n} dl_ok={ok}/2 {err}"


async def main():
    net = Net()
    items = list(S.SOURCES.items())
    jobs = [one(net, k, v[3]) for k, v in items]
    sub, rgen = S.reddit_source("r/wallpapers")
    jobs.append(one(net, "reddit:" + sub, lambda net, q, o: rgen(net, "city", o)))
    jobs.append(one(net, "similar", S.similar_source("https://upload.wikimedia.org/wikipedia/commons/thumb/4/47/New_york_times_square-terabass.jpg/1280px-New_york_times_square-terabass.jpg")))
    d, gen = S.site_source("artstation.com")
    jobs.append(one(net, "site:" + d, gen))
    jobs.append(one(net, "gallery", lambda net, q, o: S.gallery(net, "https://www.pinterest.com/search/pins/?q=" + S._q(q), o)))
    for line in await asyncio.gather(*jobs):
        print(line)
    await net.close()

asyncio.run(main())
