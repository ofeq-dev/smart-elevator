import sys, os, glob
from playwright.sync_api import sync_playwright
out=sys.argv[1]; url="file://"+os.path.abspath("out/designs.html")
exe=glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-1260/chrome-linux64/chrome"))[0]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=exe)
    for v in sys.argv[2]:
        pg=b.new_page(viewport={"width":1920,"height":1080})
        pg.on("console",lambda m:print(v,m.text)); pg.on("pageerror",lambda e:print(v,e))
        pg.goto(url+"?variant=%s&clean=1"%v); pg.wait_for_timeout(2300)
        if v=="B": pg.click("#B .keys button:nth-child(11)")
        pg.wait_for_timeout(200); pg.screenshot(path=f"{out}/{v}-opening.png")
        pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(700); pg.screenshot(path=f"{out}/{v}-move.png")
        pg.wait_for_timeout(9000); pg.screenshot(path=f"{out}/{v}-mid.png")
        pg.wait_for_function("held",timeout=90000); pg.wait_for_timeout(600); pg.screenshot(path=f"{out}/{v}-race.png")
        print(v, pg.evaluate("[t,held,document.documentElement.scrollWidth]"))
