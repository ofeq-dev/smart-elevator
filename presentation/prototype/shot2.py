import sys, os, glob
from playwright.sync_api import sync_playwright
out, look = sys.argv[1:3]
exe=glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-1260/chrome-linux64/chrome"))[0]
with sync_playwright() as p:
    pg=p.chromium.launch(executable_path=exe).new_page(viewport={"width":1920,"height":1080})
    pg.on("pageerror",lambda e:print(e))
    pg.goto("file://"+os.path.abspath("out/building-v2.html")+"?clean=1&look="+look); pg.wait_for_timeout(1500)
    pg.screenshot(path=f"{out}/v2-{look}-opening.png"); pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(2500)
    pg.evaluate("t=420"); pg.wait_for_timeout(500); pg.screenshot(path=f"{out}/v2-{look}-mid.png")
    pg.evaluate("t=960"); pg.wait_for_function("held",timeout=60000); pg.wait_for_timeout(400)
    pg.screenshot(path=f"{out}/v2-{look}-race.png"); print(look, pg.evaluate("t"))
