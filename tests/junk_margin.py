"""Ranks saved images by how much the query-named text-page prompts beat the query; sheet of the top 40 in order."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PIL import Image, ImageDraw
from loupe.ai import Clip
folder, query, sheet = sys.argv[1], sys.argv[2], sys.argv[3]
c = Clip(); c.start()
while c.status == "loading": time.sleep(0.3)
files = sorted(f for f in os.listdir(folder) if not f.endswith((".json", ".txt")))
imgs = [Image.open(os.path.join(folder, f)).convert("RGB") for f in files]
E = []
for i in range(0, len(imgs), 16): E.extend(c.image_emb(imgs[i:i+16]))
import numpy as np
E = np.stack(E)
q = c.text_emb([f"a photo of {query}", query, f"an image of {query}", f"art of {query}"]).mean(0); q /= np.linalg.norm(q)
J = c.text_emb([f"a page of text about {query}", f"an article about {query} with paragraphs of text",
                f"a screenshot of a website about {query}", f"a logo that says {query}"])
sq = E @ q; sj = (E @ J.T).max(1); d = sj - sq
order = np.argsort(-d)
for k in order[:45]: print(f"{d[k]:+.3f} sq {sq[k]:.3f} {files[k]}")
cell = 200; out = Image.new("RGB", (cell*9, cell*5), (20,20,20)); dr = ImageDraw.Draw(out)
for n, k in enumerate(order[:45]):
    t = imgs[k].copy(); t.thumbnail((cell-4, cell-24)); x, y = (n%9)*cell+2, (n//9)*cell+2
    out.paste(t, (x, y)); dr.text((x+2, y+cell-20), f"{n} {d[k]:+.3f}", fill=(255,255,0))
out.save(sheet)
