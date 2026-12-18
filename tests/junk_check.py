"""Which saved images would the judge reject now? Contact sheet of rejects plus near-pair cosines.

venv/Scripts/python tests/junk_check.py <folder> <query> <sheet.png>
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PIL import Image  # noqa: E402

from loupe.ai import Clip, Judge  # noqa: E402

folder, query, sheet = sys.argv[1], sys.argv[2], sys.argv[3]
c = Clip()
c.start()
while c.status == "loading":
    time.sleep(0.3)
files = sorted(f for f in os.listdir(folder) if not f.endswith((".json", ".txt")))
imgs = [Image.open(os.path.join(folder, f)).convert("RGB") for f in files]
embs = []
for i in range(0, len(imgs), 16):
    embs.extend(c.image_emb(imgs[i:i + 16]))
j = Judge(c, query)
bad = []
for f, e, im in zip(files, embs, imgs):
    ok, why, s = j.judge(e)
    if not ok:
        bad.append((f, why, s, im))
print(f"rejected {len(bad)} of {len(files)}")
for f, why, s, _ in bad:
    print(f"  {f} {why} {s:.3f}")
for a, b in [("001", "002"), ("003", "006"), ("006", "086"), ("118", "135")]:
    ia = next(i for i, f in enumerate(files) if f" {a}." in f)
    ib = next(i for i, f in enumerate(files) if f" {b}." in f)
    print(f"  pair {a}-{b} cos {float(embs[ia] @ embs[ib]):.3f}")
cell = 200
out = Image.new("RGB", (cell * 8, cell * max(1, (len(bad) + 7) // 8)), (20, 20, 20))
for k, (_, _, _, im) in enumerate(bad):
    t = im.copy()
    t.thumbnail((cell - 4, cell - 4))
    out.paste(t, ((k % 8) * cell + 2, (k // 8) * cell + 2))
out.save(sheet)
