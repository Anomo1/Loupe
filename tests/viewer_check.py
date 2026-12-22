"""Headless check of the 0.2 review fixes in the page: the viewer follows its image through a re-sort, Delete
removes the image on screen, and Filters offers the watermark switch. Needs the scratch test server with at
least one finished run (run tests/ui_check_v2.py first). Prints only failures and a total.
"""
import json
import re
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8766/?t=testtoken"
fails, n = [], 0


def check(ok, what):
    global n
    n += 1
    if not ok:
        fails.append(what)
        print("FAIL:", what, flush=True)


def shown_id(page):
    m = re.search(r"/api/img/(\d+)", page.get_attribute("#vImg", "src") or "")
    return int(m.group(1)) if m else None


with sync_playwright() as p:
    b = p.chromium.launch(headless=True, channel="msedge")
    page = b.new_context(viewport={"width": 1440, "height": 900}, bypass_csp=True).new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    removed = []
    page.on("request", lambda r: removed.append(json.loads(r.post_data or "{}").get("ids")) if r.url.endswith("/api/images/remove") else None)
    page.goto(BASE)
    page.wait_for_selector("#findLabel")

    page.click("#sourcesBtn")
    pop = page.locator("#sourcesPop")
    check(pop.locator("h3:has-text('Image boards')").count() == 1, "Sources has the image boards box")
    bin_ = pop.locator("input[aria-label='Image board address']")
    bin_.fill("localhost")
    bin_.press("Enter")
    check(bin_.get_attribute("aria-invalid") == "true", "an address without a dot is refused")
    bin_.fill("https://tbib.org/index.php")
    bin_.press("Enter")
    check(page.locator("#sourcesPop :text('tbib.org')").count() >= 1, "a board address is added as a tag")
    page.evaluate("() => { const c = JSON.parse(localStorage.getItem('loupe.composer.v1')); c.boards = []; localStorage.setItem('loupe.composer.v1', JSON.stringify(c)); }")
    page.keyboard.press("Escape")
    page.click("#filtersBtn")
    check(page.locator("#filtersPop:has-text('Skip images that look watermarked')").count() == 1, "Filters has the watermark switch")
    page.keyboard.press("Escape")

    page.locator(".run-item").first.click()
    page.wait_for_function("+document.getElementById('grid').dataset.count >= 4", timeout=30000)
    page.select_option("#sortSel", "found")
    page.locator(".tile").nth(2).click()
    page.wait_for_selector("#viewer:not([hidden])")
    sid = shown_id(page)
    pos0 = page.inner_text("#vPos")
    page.evaluate("""() => { const s = document.getElementById('sortSel'); s.value = 'size'; s.dispatchEvent(new Event('change')); }""")
    check(shown_id(page) == sid, "viewer keeps showing its image after a re-sort")
    page.keyboard.press("Delete")
    page.wait_for_selector(".toast:has-text('Removed 1 image')", timeout=10000)
    check(removed and removed[-1] == [sid], f"Delete removes the image on screen ({removed}, shown {sid}, was at {pos0})")
    check(shown_id(page) not in (None, sid), "viewer moves on to another image")
    page.locator(".toast button:has-text('Undo')").click()
    page.wait_for_timeout(800)
    page.keyboard.press("Escape")
    page.select_option("#sortSel", "found")

    # shift-click after the anchor image is gone must not throw
    page.locator(".tile").nth(0).click(modifiers=["Control"])
    page.locator(".tile").nth(0).focus()
    page.keyboard.press("Delete")
    page.wait_for_selector(".toast:has-text('Removed')", timeout=10000)
    page.locator(".tile").nth(1).click(modifiers=["Shift"])
    page.wait_for_timeout(300)
    page.locator(".toast button:has-text('Undo')").first.click()
    page.wait_for_timeout(800)
    check(not [e for e in errors if "Failed to load resource" not in e], f"no console errors ({errors[:3]})")
    b.close()

print(f"{n - len(fails)} of {n} passed")
sys.exit(1 if fails else 0)
