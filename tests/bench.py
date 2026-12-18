"""Fixed speed benchmark, live. Scratch data folder; the model is loaded before the clock starts.

venv/Scripts/python tests/bench.py [N=500] [query="mountain lake at sunrise"] [mode=fast]
Prints seconds to the 1st, 10th, 100th, 250th and Nth saved image, downloads made, and bytes downloaded per kept image.
"""
import asyncio
import os
import shutil
import sys
import tempfile
import time

SCRATCH = os.path.join(tempfile.gettempdir(), "loupe_bench")
shutil.rmtree(SCRATCH, ignore_errors=True)
os.environ["LOUPE_DATA"] = os.path.join(SCRATCH, "data")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from loupe import net as N  # noqa: E402
from loupe.ai import Clip  # noqa: E402
from loupe.engine import Engine  # noqa: E402
from loupe.store import Store  # noqa: E402

n = int(sys.argv[1]) if len(sys.argv) > 1 else 500
query = sys.argv[2] if len(sys.argv) > 2 else "mountain lake at sunrise"
mode = sys.argv[3] if len(sys.argv) > 3 else "fast"
STATS = {"downloads": 0, "bytes": 0}
_orig = N.Net.fetch_image


async def counted(self, url, referer=None, max_bytes=N.MAX_BYTES):
    b, ct = await _orig(self, url, referer, max_bytes)
    STATS["downloads"] += 1
    STATS["bytes"] += len(b)
    return b, ct
N.Net.fetch_image = counted


async def main():
    store = Store()
    store.set_settings({"out_dir": os.path.join(SCRATCH, "out"), "pc_folders": [], "workers": int(os.environ.get("LOUPE_WORKERS", "12"))})
    clip = Clip()
    t0 = time.time()
    clip.start()
    while clip.status == "loading":
        await asyncio.sleep(0.2)
    print(f"model ready in {time.time() - t0:.1f}s ({clip.status})")
    eng = Engine(store, clip, None)
    eng.bind(asyncio.get_running_loop(), watch=False)
    marks = {1: None, 10: None, 100: None, 250: None, n: None}
    t = time.time()
    rid = await eng.start_run({"query": query, "target": n, "mode": mode})
    run = eng.get(rid)
    while run.active:
        await asyncio.sleep(0.1)
        for k in marks:
            if marks[k] is None and run.saved >= k:
                marks[k] = time.time() - t
    total = time.time() - t
    for k in sorted(marks):
        if k <= n:
            print(f"  image {k:5}: {marks[k] if marks[k] is None else round(marks[k], 1)} s")
    print(f"total {total:.1f}s, saved {run.saved}/{n}, {run.state}; downloads {STATS['downloads']}, "
          f"{STATS['bytes'] / 1048576:.0f} MB, {STATS['bytes'] / max(1, run.saved) / 1048576:.2f} MB per kept image")
    print("ledger", dict(run.ledger))
    await eng.stop_all()

asyncio.run(main())
