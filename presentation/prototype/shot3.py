import os, glob
from playwright.sync_api import sync_playwright
exe=glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-1260/chrome-linux64/chrome"))[0]
with sync_playwright() as p:
    pg=p.chromium.launch(executable_path=exe).new_page(viewport={"width":1920,"height":1080})
    pg.on("pageerror",lambda e:print(e)); pg.goto("file://"+os.path.abspath("out/one-call.html")); pg.wait_for_timeout(600)
    for i in range(8):
        if i: pg.keyboard.press("ArrowRight")
        if i==4: pg.wait_for_timeout(2300); pg.screenshot(path="out/designs/v3-4mid.png")
        pg.wait_for_function("!playing"); pg.wait_for_timeout(600); pg.screenshot(path=f"out/designs/v3-{i}.png")
