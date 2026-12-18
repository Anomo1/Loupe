"""Measures whether CLIP separates watermarked stock previews from clean images (to pick a watermark cut).

Watermarked set: stock-site previews found through site: search (they carry the site's watermark).
Clean set: images Loupe saved from free sources in a folder you pass.
venv/Scripts/python tests/watermark_check.py <clean_folder> <sheet.png>
"""
import asyncio
import io
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from loupe import sources as S  # noqa: E402
from loupe.ai import Clip  # noqa: E402
from loupe.net import Net  # noqa: E402

clean_dir, sheet = sys.argv[1], sys.argv[2]
WM = ["a stock photo with a watermark across it", "an image covered by a transparent watermark logo", "a preview image with repeated watermark text"]
OK = ["a photo", "a clean photograph", "an image"]


async def stock(q, domain):
    net = Net()
    out = []
    _, gen = S.site_source(domain)
    try:
        async for page in gen(net, q, {"safe": True}):
            for c in page[:14]:
                try:
                    b, _ = await net.fetch_image(c.url)
                    out.append(Image.open(io.BytesIO(b)).convert("RGB"))
                except Exception:
                    pass
            break
    except Exception as e:
        print("source failed", domain, e)
    await net.close()
    return out


async def gather():
    res = []
    for q, d in [("mountain lake", "shutterstock.com"), ("city street", "dreamstime.com"), ("dog", "alamy.com"), ("forest", "123rf.com")]:
        res += await stock(q, d)
    return res
wm_imgs = asyncio.run(gather())
clean = [Image.open(os.path.join(clean_dir, f)).convert("RGB") for f in sorted(os.listdir(clean_dir)) if not f.endswith((".json", ".txt"))][:80]
c = Clip()
c.start()
while c.status == "loading":
    time.sleep(0.3)


def emb(imgs):
    return np.concatenate([c.image_emb(imgs[i:i + 16]) for i in range(0, len(imgs), 16)]) if imgs else np.zeros((0, 768), np.float32)


tw = c.text_emb(WM)
to = c.text_emb(OK)
EW, EC = emb(wm_imgs), emb(clean)
mw = (EW @ tw.T).max(1) - (EW @ to.T).max(1)
mc = (EC @ tw.T).max(1) - (EC @ to.T).max(1)
print(f"watermarked n={len(mw)}  margin p10 {np.percentile(mw, 10):.3f} median {np.median(mw):.3f}")
print(f"clean       n={len(mc)}  margin p90 {np.percentile(mc, 90):.3f} p99 {np.percentile(mc, 99):.3f} max {mc.max():.3f}")
for cut in np.arange(-0.02, 0.06, 0.005):
    print(f"cut {cut:+.3f}: catches {np.mean(mw > cut) * 100:5.1f}% of watermarked, wrongly drops {np.mean(mc > cut) * 100:5.1f}% of clean")
cell = 150
items = sorted([(m, im, "W") for m, im in zip(mw, wm_imgs)] + [(m, im, "C") for m, im in zip(mc, clean)], key=lambda x: -x[0])[:48]
out = Image.new("RGB", (cell * 8, cell * 6), (20, 20, 20))
d = ImageDraw.Draw(out)
for k, (m, im, tag) in enumerate(items):
    t = im.copy(); t.thumbnail((cell - 4, cell - 18)); x, y = (k % 8) * cell + 2, (k // 8) * cell + 2
    out.paste(t, (x, y)); d.text((x + 2, y + cell - 16), f"{tag} {m:+.3f}", fill=(255, 255, 0) if tag == "W" else (120, 220, 255))
out.save(sheet)
