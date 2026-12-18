"""A real run from the command line, in a scratch data folder (never the real one).

venv/Scripts/python tests/run_cli.py "cyberpunk city night" 30 [fast|best] [--again]
--again runs the same query a second time in the same scratch folder (history duplicates must not come back).
"""
import asyncio
import os
import sys
import tempfile
import time

SCRATCH = os.environ.get("LOUPE_TEST_DIR") or os.path.join(tempfile.gettempdir(), "loupe_cli")
os.environ["LOUPE_DATA"] = os.path.join(SCRATCH, "data")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from loupe.ai import Clip  # noqa: E402
from loupe.engine import BUCKETS, Engine  # noqa: E402
from loupe.store import Store  # noqa: E402

query = sys.argv[1] if len(sys.argv) > 1 else "cyberpunk city night"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 30
mode = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else "fast"
again = "--again" in sys.argv
if "--no-text-rule" in sys.argv:  # to measure what the text-page rule would cut
    from loupe.ai import Judge
    Judge.TEXT_MARGIN = 9


async def one(eng, label):
    t = time.time()
    rid = await eng.start_run({"query": query, "target": n, "mode": mode})
    run = eng.get(rid)
    last = 0
    while run.active:
        await asyncio.sleep(1)
        if time.time() - last > 10:
            last = time.time()
            print(f"  {time.time() - t:5.0f}s saved {run.saved}/{run.target} staged {len(run.staged)} {run.message}", flush=True)
    v = run.view()
    files = [f for f in os.listdir(v["folder"]) if not f.endswith((".json", ".txt"))]
    print(f"{label}: {v['state']} saved={v['saved']}/{v['target']} files_in_folder={len(files)} in {time.time() - t:.0f}s")
    print("  " + v["message"])
    for k, c in sorted(v["ledger"].items(), key=lambda x: -x[1]):
        print(f"  {c:5} {BUCKETS.get(k, k)}")
    for s in v["sources"]:
        print(f"  {s['label']:22} {s['status']:9} found {s['found']:4} tried {s['tried']:4} saved {s['saved']:3} {s['error']}")
    return v


async def main():
    store = Store()
    store.set_settings({"out_dir": os.path.join(SCRATCH, "out"), "pc_folders": []})
    clip = Clip()
    clip.start()
    eng = Engine(store, clip, None)
    eng.bind(asyncio.get_running_loop(), watch=False)
    await one(eng, "run 1")
    if again:
        await one(eng, "run 2 (same words)")
    await eng.stop_all()


asyncio.run(main())
