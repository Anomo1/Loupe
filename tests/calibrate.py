"""Measures CLIP and pHash thresholds on real downloads. Writes contact sheets to tests/out/ for a visual check."""
import asyncio, io, os, sys, random
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from loupe import sources as S, imaging
from loupe.net import Net
from loupe.ai import Clip, Judge, JUNK

OUT = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(OUT, exist_ok=True)
QUERIES = sys.argv[1:] or ["cyberpunk city night", "golden retriever puppy", "brutalist architecture"]


async def gather(net, q, n=70):
    cands = []
    for key in ["pinterest", "brave", "pixabay", "deviantart", "imgur"]:
        try:
            async for page in S.SOURCES[key][3](net, q, {"safe": True}):
                cands += page[:16]
                break
        except Exception:
            pass
    random.shuffle(cands)
    imgs = []

    async def dl(c):
        try:
            b, _ = await net.fetch_image(c.url, c.referer)
            im, ext, w, h, an = imaging.decode(b)
            im.thumbnail((448, 448))
            imgs.append((c, im))
        except Exception:
            pass
    await asyncio.gather(*[dl(c) for c in cands[:n]])
    return imgs


def sheet(items, path, label):
    W = 8
    rows = (len(items) + W - 1) // W
    canvas = Image.new("RGB", (W * 160, max(1, rows) * 180), "white")
    d = ImageDraw.Draw(canvas)
    for i, (im, txt) in enumerate(items):
        t = im.copy(); t.thumbnail((156, 156))
        x, y = (i % W) * 160, (i // W) * 180
        canvas.paste(t, (x + 2, y + 2))
        d.text((x + 2, y + 162), txt, fill="black")
    canvas.save(path)


async def main():
    clip = Clip(); clip._load()
    print("clip", clip.status, clip.detail)
    net = Net()
    allpos = []
    for q in QUERIES:
        imgs = await gather(net, q)
        e = clip.image_emb([im for _, im in imgs])
        j = Judge(clip, q)
        rows = []
        for (c, im), v in zip(imgs, e):
            sq = float(j.tq @ v); sj = j.tj @ v
            ok, why, sc = j.judge(v)
            rows.append((sq, float(sj.max()), JUNK[int(sj.argmax())], ok, im, c.source))
        rows.sort(key=lambda r: r[0])
        sqs = np.array([r[0] for r in rows])
        print(f"\n[{q}] n={len(rows)} text-sim p5={np.percentile(sqs,5):.3f} p25={np.percentile(sqs,25):.3f} med={np.median(sqs):.3f} p95={np.percentile(sqs,95):.3f} rejected={sum(1 for r in rows if not r[3])}")
        for r in rows[:6]:
            print(f"   low  q={r[0]:.3f} junk={r[1]:.3f} ({r[2]}) ok={r[3]} {r[5]}")
        sheet([(r[4], f"{r[0]:.3f}/{r[1]:.3f} {'OK' if r[3] else 'NO'}") for r in rows], os.path.join(OUT, f"cal_{q.replace(' ', '_')}.png"), q)
        # example-image similarity: take the 3 highest as "liked", measure others in and across queries
        top = e[np.argsort([-float(j.tq @ v) for v in e])[:3]]
        allpos.append((q, top, e))
    print("\nimage-image cosine to the centroid of 3 liked examples:")
    for q, top, _ in allpos:
        c = top.mean(0); c /= np.linalg.norm(c)
        for q2, _, e2 in allpos:
            s = e2 @ c
            print(f"   liked[{q[:14]:14}] vs images of [{q2[:14]:14}] med={np.median(s):.3f} p10={np.percentile(s,10):.3f} p90={np.percentile(s,90):.3f}")
    # pHash and CLIP on edited copies
    _, im0 = (await gather(net, "mountain lake", 6))[0]
    variants = {"resize50": im0.resize((im0.width // 2, im0.height // 2)), "jpeg30": Image.open(io.BytesIO(_jpeg(im0, 30))).convert("RGB"),
                "crop90": im0.crop((im0.width // 20, im0.height // 20, im0.width * 19 // 20, im0.height * 19 // 20)),
                "mirror": im0.transpose(Image.FLIP_LEFT_RIGHT), "text": _wm(im0)}
    h0 = imaging.phash(im0); e0 = clip.image_emb([im0])[0]
    for k, v in variants.items():
        print(f"   edit {k:9} hamming={imaging.hamming_min(imaging.phash(v), np.array([h0], np.int64)):2d} cos={float(clip.image_emb([v])[0] @ e0):.3f}")
    hs = [imaging.phash(im) for _, _, e in allpos for im in []]
    allimgs = [im for q in QUERIES for im in []]
    await net.close()


def _jpeg(im, q):
    b = io.BytesIO(); im.save(b, "JPEG", quality=q); return b.getvalue()


def _wm(im):
    im = im.copy(); d = ImageDraw.Draw(im)
    d.text((im.width // 3, im.height // 2), "WATERMARK SAMPLE", fill="white")
    return im

asyncio.run(main())
