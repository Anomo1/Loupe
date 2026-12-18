"""Times a CLIP load (prints source and seconds). Run twice: the second should use data/model/fp16."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from loupe.ai import Clip, LOCAL  # noqa: E402

t = time.time()
had = (LOCAL / "fp16" / "config.json").exists()
c = Clip(on_status=lambda s, d: print(f"{time.time() - t:6.1f}s {s} {d}", flush=True))
c.start()
while c.status == "loading":
    time.sleep(0.5)
print(f"done {c.status} in {time.time() - t:.1f}s, local copy before: {had}, after: {(LOCAL / 'fp16' / 'config.json').exists()}")
