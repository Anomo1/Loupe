"""Live: a 100-image search through the UI in headless Chromium (test server must be running). Prints failures and a total.

venv/Scripts/python tests/ui_run100.py "<words>" [100] [best]
"""
import os
import sys
import time

from playwright.sync_api import sync_playwright

Q = sys.argv[1] if len(sys.argv) > 1 else "brutalist concrete architecture"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 100
MODE = sys.argv[3] if len(sys.argv) > 3 else "fast"
BASE = "http://127.0.0.1:8766/?t=testtoken"
SHOTS = os.path.join(os.environ.get("TEMP", "."), "loupe_ui", "shots")
fails, n = [], 0


def check(ok, what):
    global n
    n += 1
    if not ok:
        fails.append(what)
        print("FAIL:", what, flush=True)


with sync_playwright() as p:
    b = p.chromium.launch(headless=True, channel="msedge")
    page = b.new_context(viewport={"width": 1440, "height": 900}, bypass_csp=True).new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE)
    page.wait_for_selector("#findLabel")
    page.fill("#q", Q)
    page.fill("#count", str(N))
    page.click(f".seg-b[data-mode={MODE}]")
    t = time.time()
    page.click("#findBtn")
    page.wait_for_selector("#runView:not([hidden])")
    page.wait_for_function(f"+document.getElementById('grid').dataset.count >= {N} && !document.querySelector('#runActions [data-i=pause]')", timeout=900000)
    secs = time.time() - t
    page.wait_for_timeout(1500)
    tiles = int(page.get_attribute("#grid", "data-count"))
    check(tiles == N, f"{N} tiles shown ({tiles})")
    nums = page.inner_text("#runNums")
    check(f"{N} of {N}" in nums.replace(",", ""), f"counts ({nums})")
    page.click("#detailsBtn")
    page.screenshot(path=f"{SHOTS}/run{N}_{MODE}.png")
    print(f"took {secs:.0f}s; {nums}")
    print(page.inner_text("#ledger"))
    broken = page.evaluate("[...document.querySelectorAll('#grid .tile img')].filter(i => i.complete && i.naturalWidth === 0).length")
    check(broken == 0, f"broken thumbnails: {broken}")
    check(not errors, f"console errors: {errors[:5]}")
    b.close()
print(f"{n - len(fails)} of {n} passed")
