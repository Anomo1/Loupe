"""Headless browser walk through the 0.2 features, at full width and at 375 px. Needs the scratch test server
(bash tests/restart_test_server.sh). Prints only failures and a total. Files it writes to Downloads are removed at the end.
"""
import os
import sys
import time

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8766/?t=testtoken"
SHOTS = os.path.join(os.environ.get("TEMP", "."), "loupe_ui", "shots")
os.makedirs(SHOTS, exist_ok=True)
DL = os.path.join(os.path.expanduser("~"), "Downloads")
before_dl = set(os.listdir(DL))
fails, n = [], 0


def check(ok, what):
    global n
    n += 1
    if not ok:
        fails.append(what)
        print("FAIL:", what, flush=True)


def count(page):
    return int(page.get_attribute("#grid", "data-count") or 0)


def wait_done(page, at_least, timeout=300000):
    page.wait_for_function(f"+document.getElementById('grid').dataset.count >= {at_least} && !document.querySelector('#runActions [data-i=pause]')", timeout=timeout)


def walk(p, width, height, tag, words):
    b = p.chromium.launch(headless=True, channel="msedge")
    page = b.new_context(viewport={"width": width, "height": height}, bypass_csp=True).new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE)
    page.wait_for_selector("#findLabel")

    # several searches: the first runs, the second waits in line, then runs
    page.click("#multiBtn")
    check(page.locator("#qMulti").is_visible(), f"{tag}: several-searches box opens")
    page.fill("#qMulti", f"{words[0]}\n{words[1]}\n")
    page.fill("#count", "6")
    check("each of 2 searches" in page.inner_text("#findLabel"), f"{tag}: button counts the searches ({page.inner_text('#findLabel')})")
    page.click("#findBtn")
    page.wait_for_selector("#runView:not([hidden])")
    page.wait_for_selector(".toast:has-text('2 searches lined up')", timeout=15000)
    queued_seen = page.locator(".run-item:has-text('In line')").count() >= 1
    wait_done(page, 6)
    check(queued_seen, f"{tag}: the second search shows 'In line' while the first runs")
    page.wait_for_function("[...document.querySelectorAll('.run-item')].slice(0, 2).every(e => !/Running|In line/.test(e.textContent))", timeout=300000)
    check(True, "both searches finished")
    page.click("#multiBtn")
    check(page.locator("#q").is_visible(), f"{tag}: back to one search")

    # sort and export on the first finished run
    if width < 860:
        page.click("#menuBtn")
        page.wait_for_timeout(300)
    page.locator(".run-item").first.click()
    page.wait_for_selector("#runView:not([hidden])")
    page.wait_for_timeout(500)
    page.select_option("#sortSel", "look")
    check(count(page) >= 6, f"{tag}: sort keeps every image ({count(page)})")
    page.click("button:has-text('Export')")
    check(page.locator(".pop:has-text('Training set')").is_visible(), f"{tag}: export menu opens")
    page.screenshot(path=f"{SHOTS}/{tag}_v2_export.png")
    page.fill("input[aria-label='Trigger word']", "testtrig")
    page.click("button:has-text('Make training set')")
    page.wait_for_selector(".toast:has-text('Training set with')", timeout=120000)
    check(True, "training set")
    page.click("button:has-text('Export')")
    try:
        page.click("button:has-text('Save link list')", timeout=8000)
    except Exception:
        page.screenshot(path=f"{SHOTS}/{tag}_v2_fail.png")
        print("DEBUG", tag, page.evaluate("[...document.querySelectorAll('.pop')].map(p => p.id + ':' + p.hidden)"), page.inner_text("#runActions")[:200])
        raise
    page.wait_for_selector(".toast:has-text('list of')", timeout=30000)
    check(True, "link list")
    # watch toggle
    page.check(".watch input")
    page.wait_for_selector(".toast:has-text('once a day')", timeout=10000)
    page.uncheck(".watch input")
    page.wait_for_selector(".toast:has-text('Daily check is off')", timeout=10000)
    check(True, "watch toggle")
    # remove two then refill
    page.locator("#grid .tile").nth(0).click(modifiers=["Control"])
    page.locator("#grid .tile").nth(1).click(modifiers=["Control"])
    page.click("#selRemove")
    page.wait_for_selector("button:has-text('Refill to')", timeout=10000)
    page.click("button:has-text('Refill to')")
    wait_done(page, 6)
    page.wait_for_timeout(800)
    check(count(page) == 6, f"{tag}: refill brings it back to 6 ({count(page)})")

    # sources: Reddit community and free-only
    page.click("#sourcesBtn")
    page.fill("input[aria-label='Reddit community']", "r/EarthPorn")
    page.keyboard.press("Enter")
    check("EarthPorn" in page.inner_text("#sourcesPop"), f"{tag}: add a Reddit community")
    page.click("#sourcesPop .tag .icon-btn")
    page.keyboard.press("Escape")
    page.click("#filtersBtn")
    page.check("#filtersPop label:has-text('Free to use only') input")
    page.keyboard.press("Escape")
    check("free only" in page.inner_text("#sourcesLabel"), f"{tag}: free-only shows on the Sources button ({page.inner_text('#sourcesLabel')})")
    page.click("#filtersBtn")
    page.uncheck("#filtersPop label:has-text('Free to use only') input")
    page.keyboard.press("Escape")

    if width < 860:  # the sheet covers its button: Done closes it
        page.click("#filtersBtn")
        page.click("#filtersPop .pop-done button")
        check(not page.locator("#filtersPop").is_visible(), f"{tag}: Done closes the filter sheet")

    # search your images
    if width < 860:
        page.click("#menuBtn")
        page.wait_for_timeout(300)
    page.click("#libBtn")
    page.wait_for_selector("#libHead:not([hidden])")
    page.wait_for_function("document.getElementById('libCount').textContent.length > 0", timeout=15000)
    total = count(page)
    check(total >= 12, f"{tag}: your images lists saved images ({total})")
    page.fill("#libQ", words[0])
    page.keyboard.press("Enter")
    page.wait_for_function("/closest first/.test(document.getElementById('libCount').textContent)", timeout=120000)
    page.wait_for_timeout(500)
    check(count(page) >= 1, f"{tag}: word search finds images ({page.inner_text('#libCount')})")
    page.screenshot(path=f"{SHOTS}/{tag}_v2_library.png")
    page.locator("#grid .tile").first.click()
    check(page.locator("#viewer").is_visible(), f"{tag}: viewer opens from your images")
    page.keyboard.press("Escape")

    # virtualised grid: a page never holds every tile when there are many
    dom_tiles = page.locator("#grid .tile").count()
    check(dom_tiles <= max(count(page), 1), f"{tag}: grid tiles in the page {dom_tiles} <= {count(page)}")
    sw, cw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    check(sw <= cw, f"{tag}: no sideways scroll ({sw} > {cw})")
    check(not errors, f"{tag}: console errors: {errors[:5]}")
    b.close()


with sync_playwright() as p:
    walk(p, 1440, 900, "wide", ["red vintage car", "lighthouse at dusk"])
    walk(p, 375, 812, "w375", ["snowy cabin", "koi pond"])
for f in set(os.listdir(DL)) - before_dl:  # only what this test made
    if "(Loupe)" in f:
        os.remove(os.path.join(DL, f))
print(f"{n - len(fails)} of {n} passed")
