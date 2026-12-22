"""Makes the README screenshots from a real search on the scratch test server (bash tests/restart_test_server.sh).
Uses only sources whose licence needs no credit (Pexels, Pixabay, StockSnap). Writes docs/*.png.
"""
import os
import sys
import time

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8766"
TOK = "testtoken"
DOCS = os.path.join(os.path.dirname(__file__), "..", "docs")
os.makedirs(DOCS, exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, channel="msedge")
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1, bypass_csp=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{BASE}/?t={TOK}")
    page.wait_for_selector("#findLabel")
    r = page.request.post(f"{BASE}/api/runs", headers={"X-Loupe-Token": TOK}, data={
        "query": "mountain lake at sunrise", "target": 40, "sources": ["pexels", "pixabay", "stocksnap"],
        "free_only": True, "mode": "best", "min_w": 800, "min_h": 600})
    if r.status != 200:
        sys.exit(f"run refused: {r.status} {r.text()[:200]}")
    page.reload()
    page.wait_for_selector(".run-item")
    page.locator(".run-item").first.click()
    t0 = time.time()
    while time.time() - t0 < 300:
        if int(page.get_attribute("#grid", "data-count") or 0) >= 40 and not page.locator("#runActions [data-i=pause]").count():
            break
        page.wait_for_timeout(1000)
    page.wait_for_timeout(2500)  # thumbnails decoded
    page.screenshot(path=os.path.join(DOCS, "run.png"))
    page.locator(".tile").nth(4).click()
    page.wait_for_selector("#viewer:not([hidden])")
    page.wait_for_function("document.getElementById('vImg').complete && document.getElementById('vImg').naturalWidth > 0", timeout=30000)
    page.wait_for_timeout(600)
    page.screenshot(path=os.path.join(DOCS, "viewer.png"))
    page.keyboard.press("Escape")
    page.click("#sourcesBtn")
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(DOCS, "sources.png"))
    b.close()
print("errors:", errors[:3] if errors else "none")
