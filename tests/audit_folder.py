"""Audits a folder Loupe filled: exact and near duplicate pairs, sizes, and a contact sheet to look at.

venv/Scripts/python tests/audit_folder.py <folder> [sheet.png]
"""
import itertools
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PIL import Image  # noqa: E402

from loupe import imaging  # noqa: E402

folder = sys.argv[1]
sheet = sys.argv[2] if len(sys.argv) > 2 else None
files = sorted(f for f in os.listdir(folder) if not f.endswith((".json", ".txt")))
rows = []
for f in files:
    b = open(os.path.join(folder, f), "rb").read()
    rgb, ext, w, h, _ = imaging.decode(b)
    rows.append((f, imaging.sha256(b), imaging.phash(rgb), w, h, rgb))
shas = {}
for f, s, *_ in rows:
    shas.setdefault(s, []).append(f)
exact = [v for v in shas.values() if len(v) > 1]
near = [(a[0], b[0], d) for a, b in itertools.combinations(rows, 2)
        if (d := bin((a[2] ^ b[2]) & 0xFFFFFFFFFFFFFFFF).count("1")) <= 10]
small = [r[0] for r in rows if r[3] < 500 or r[4] < 500]
print(f"files {len(rows)}  exact dup groups {len(exact)}  near pairs (hamming<=10) {len(near)}  under 500px {len(small)}")
for a, b, d in near[:20]:
    print(f"  near {d}: {a} | {b}")
if sheet:
    cell = 160
    cols = 20
    img = Image.new("RGB", (cols * cell, ((len(rows) + cols - 1) // cols) * cell), (20, 21, 23))
    for i, r in enumerate(rows):
        t = r[5].copy()
        t.thumbnail((cell - 4, cell - 4))
        img.paste(t, ((i % cols) * cell + 2, (i // cols) * cell + 2))
    img.save(sheet)
    print("sheet", sheet)
