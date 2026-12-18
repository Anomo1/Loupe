"""Scores a folder with the LAION aesthetic predictor; contact sheet sorted low to high. Used to pick the quality cut.

venv/Scripts/python tests/aesthetic_check.py <folder> <sheet.png>
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np
from PIL import Image, ImageDraw
from loupe.ai import Clip, aesthetic
folder, sheet = sys.argv[1], sys.argv[2]
c = Clip(); c.start()
while c.status == "loading":
    time.sleep(0.3)
files = sorted(f for f in os.listdir(folder) if not f.endswith((".json", ".txt")))
imgs = [Image.open(os.path.join(folder, f)).convert("RGB") for f in files]
E = np.concatenate([c.image_emb(imgs[i:i + 16]) for i in range(0, len(imgs), 16)])
sc = aesthetic(E)
print(f"n {len(sc)} min {sc.min():.2f} p10 {np.percentile(sc, 10):.2f} median {np.median(sc):.2f} p90 {np.percentile(sc, 90):.2f} max {sc.max():.2f}")
order = np.argsort(sc)
pick = list(order[:24]) + list(order[-16:])
cell = 160
out = Image.new("RGB", (cell * 8, cell * 5), (20, 20, 20)); d = ImageDraw.Draw(out)
for n, k in enumerate(pick):
    t = imgs[k].copy(); t.thumbnail((cell - 4, cell - 20)); x, y = (n % 8) * cell + 2, (n // 8) * cell + 2
    out.paste(t, (x, y)); d.text((x + 2, y + cell - 18), f"{sc[k]:.2f}", fill=(255, 255, 0))
out.save(sheet)
