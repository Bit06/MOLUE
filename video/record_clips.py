"""Record the silent screen clips for the MOLUE video (see video/SCRIPT.md).

    python build_site.py            # once, so _site/ exists
    python video/record_clips.py    # about 4 minutes; one Edge window opens and closes per shot
    python video/record_clips.py 3  # only shot 3

Needs `pip install playwright` and `python -m playwright install ffmpeg` (the video encoder).
It drives the Edge already on the computer, so no browser is downloaded. Clips go to
video/clips/ as .webm, which Clipchamp opens; a few still frames go to video/clips/stills/.
"""
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import view_map  # noqa: E402  (its server sends files compressed, which antivirus programs prefer)

OUT = ROOT / "video" / "clips"
SIZE = {"width": 1920, "height": 1080}
PORT = 8341
URL = f"http://localhost:{PORT}/"


class Handler(view_map.Handler):
    def __init__(self, *args):
        super(view_map.Handler, self).__init__(*args, directory=str(ROOT / "_site"))


def scroll(page, pixels, seconds):
    """Scroll smoothly, as a person would."""
    steps = int(seconds * 30)
    for _ in range(steps):
        page.mouse.wheel(0, pixels / steps)
        time.sleep(1 / 30)


def still(page, name):
    page.screenshot(path=str(OUT / "stills" / f"{name}.png"))


def open_map(page, design="improved"):
    page.goto(URL + f"map/?design={design}")
    page.wait_for_selector("#start:not([disabled])", timeout=120_000)


# ---- the shots, in the order of SCRIPT.md ----------------------------------------------------

def shot1(page):
    page.goto(URL)
    time.sleep(5)
    still(page, "1a")
    scroll(page, 900, 9)
    time.sleep(2)
    still(page, "1b")


def shot2(page):
    open_map(page)
    page.click("#start")
    page.click("#camera button[data-v=follow]")
    time.sleep(12)
    still(page, "2a")
    time.sleep(13)
    still(page, "2b")


def shot3(page):
    open_map(page)
    page.click("#start")
    time.sleep(2)
    page.click("#next")
    time.sleep(10)
    still(page, "3a")
    time.sleep(10)
    still(page, "3b")
    time.sleep(8)
    still(page, "3c")


def shot4(page):
    open_map(page)
    page.click("#start")
    page.click("#camera button[data-v=route]")
    page.click("#speed button[data-v='600']")
    time.sleep(10)
    still(page, "4a")
    time.sleep(10)
    still(page, "4b")


def shot5(page):
    open_map(page)
    page.click("#start")
    time.sleep(1)
    page.click("#open-report")
    time.sleep(4)
    still(page, "5a")
    page.mouse.move(960, 540)
    scroll(page, 1400, 12)
    time.sleep(3)
    still(page, "5b")


def shot6(page):
    page.goto(URL + "network/")
    page.wait_for_selector("#replay", timeout=120_000)
    time.sleep(12)
    still(page, "6a")
    time.sleep(12)
    still(page, "6b")
    time.sleep(8)
    still(page, "6c")


def shot7(page):
    page.goto(URL + "paper/")
    time.sleep(4)
    still(page, "7a")
    page.mouse.move(960, 540)
    scroll(page, 2600, 12)
    time.sleep(2)
    page.goto(URL)
    time.sleep(1)
    page.mouse.move(960, 540)
    scroll(page, 4000, 3)
    time.sleep(5)
    still(page, "7b")


SHOTS = {1: ("1_front_page", shot1), 2: ("2_bus_leaves", shot2), 3: ("3_at_a_receiver", shot3),
         4: ("4_whole_road", shot4), 5: ("5_report", shot5), 6: ("6_network", shot6), 7: ("7_paper", shot7)}


def main():
    want = [int(a) for a in sys.argv[1:]] or list(SHOTS)
    if not (ROOT / "_site" / "index.html").exists():
        sys.exit("Run python build_site.py first.")
    (OUT / "stills").mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        # A visible window, so the 3D map uses the graphics card.
        browser = p.chromium.launch(channel="msedge", headless=False,
                                    args=["--window-position=0,0", "--hide-scrollbars"])
        for n in want:
            name, shot = SHOTS[n]
            ctx = browser.new_context(viewport=SIZE, record_video_dir=str(OUT / "raw"), record_video_size=SIZE)
            page = ctx.new_page()
            started = time.time()
            shot(page)
            video = page.video
            ctx.close()
            video.save_as(str(OUT / f"{name}.webm"))
            video.delete()
            print(f"{name}.webm  {time.time() - started:.0f} s")
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    main()
