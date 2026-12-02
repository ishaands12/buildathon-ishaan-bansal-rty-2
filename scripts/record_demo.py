"""Record the demo: one continuous, unedited browser session against a running Drizzy server.

    python3 scripts/record_demo.py http://127.0.0.1:8765

Everything on screen is the live app. Captions are an overlay added by this script.
Needs Playwright's Chromium and ffmpeg. Writes dashboard/static/demo.mp4.
"""

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dashboard" / "static" / "demo.mp4"
BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8765"
CAPTION = """
(() => {
  const show = () => {
    if (!document.body || document.getElementById('demo-cap')) return;
    const bar = document.createElement('div');
    bar.id = 'demo-cap';
    bar.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:9999;max-width:1080px;' +
      'padding:13px 24px;border-radius:12px;background:rgba(8,11,14,.94);border:1px solid #9adecc;color:#eef2f8;' +
      'font:600 20px/1.35 "Instrument Sans","Avenir Next",sans-serif;text-align:center;box-shadow:0 12px 40px rgba(0,0,0,.6)';
    bar.textContent = sessionStorage.getItem('demo-cap') || '';
    bar.hidden = !bar.textContent;
    document.body.append(bar);
  };
  document.addEventListener('DOMContentLoaded', show);
  show();
})();
"""


def main():
    started = time.time()
    folder = Path(tempfile.mkdtemp(prefix="drizzy-demo-"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 720},
                                      record_video_dir=str(folder), record_video_size={"width": 1280, "height": 720})
        context.add_init_script(CAPTION)
        page = context.new_page()
        page.set_default_timeout(15000)

        def caption(text):
            page.evaluate("""text => { sessionStorage.setItem('demo-cap', text);
                const bar = document.getElementById('demo-cap'); if (bar) { bar.textContent = text; bar.hidden = !text; } }""", text)

        def scroll(top):
            page.evaluate("top => window.scrollTo({top, behavior: 'smooth'})", top)

        def step(label, action):
            try:
                action()
            except Exception as error:  # keep the take going; the log says what was skipped
                print(f"skipped {label}: {type(error).__name__}: {str(error)[:120]}", flush=True)

        def mark(label):
            print(f"{time.time() - started:5.1f}s {label}", flush=True)

        # 1. Overview
        page.goto(BASE + "/")
        caption("Drizzy: prompt a game into existence, then watch an agent play it.")
        page.wait_for_timeout(3200)
        scroll(560)
        caption("A model can write a game in four seconds. It cannot tell you whether the game works.")
        page.wait_for_timeout(3800)
        mark("overview")

        # 2. Forge a new game live
        page.goto(BASE + "/forge")
        caption("The Forge: describe a game in a sentence.")
        page.wait_for_timeout(900)
        page.locator("#prompt").click()
        page.keyboard.type("Four in a row on a 5x5 board with gravity against a random opponent. "
                           "Moves are column numbers. A win scores 10.", delay=22)
        page.wait_for_timeout(500)
        page.locator("#build").click()
        caption("The model writes it. Guardrails check the code. The harness playtests three full games.")
        step("forge result", lambda: page.locator("#result a.btn.primary").wait_for(timeout=75000))
        page.wait_for_timeout(1200)
        scroll(520)
        caption("It passed the playtest, so it is published. Zero changes to the harness core.")
        page.wait_for_timeout(3600)
        mark("forge")

        # 3. The unchanged harness plays the new game
        step("open forged game", lambda: page.locator("#result a.btn.primary").click())
        page.wait_for_timeout(1200)
        caption("The same loop that plays 2048 now plays a game it had never seen.")
        step("run forged", lambda: page.locator("#start").click())
        page.wait_for_timeout(5200)
        mark("play forged")

        # 4. The model plays; the harness still decides
        page.goto(BASE + "/play?game=wordle&player=model")
        page.wait_for_timeout(1200)
        caption("Model in the loop: it proposes each Wordle guess. The harness gates and verifies every one.")
        step("run model", lambda: page.locator("#start").click())
        step("model finished", lambda: page.wait_for_function(
            "document.querySelector('#status').textContent === 'Finished'", timeout=40000))
        caption("Player and Coach are model calls. The Coach saves a lesson the next run will read.")
        page.wait_for_timeout(3800)
        mark("model run")

        # 5. Error, recovery, and asking the Coach
        page.goto(BASE + "/play")
        page.wait_for_timeout(1000)
        caption("Guardrails: three illegal proposals are rejected, the strategy is rewritten, the recovery is linked.")
        step("error demo", lambda: page.locator("#proof").click())
        step("incident", lambda: page.locator("#incident a").first.wait_for(timeout=20000))
        page.wait_for_timeout(2600)
        step("stop", lambda: page.locator("#stop").click())
        page.wait_for_timeout(900)

        def ask():
            page.locator("#chat-text").click()
            page.keyboard.type("Why were the first moves rejected?", delay=18)
            page.keyboard.press("Enter")
        step("ask coach", ask)
        caption("Ask the Coach. It answers from this run's events and links the one that matters.")
        step("coach reply", lambda: page.locator("#thread li", has_text="Coach · model").last.wait_for(timeout=20000))
        page.wait_for_timeout(3200)
        mark("recovery + coach")

        # 6. A person plays, with hints and the Director
        page.goto(BASE + "/arcade?game=2048")
        page.wait_for_timeout(1800)
        caption("You can play too. Your moves pass through the same guardrails and verifier.")
        for key in ("ArrowLeft", "ArrowDown", "ArrowLeft", "ArrowDown", "ArrowRight", "ArrowDown"):
            page.keyboard.press(key)
            page.wait_for_timeout(420)
        step("hint", lambda: page.get_by_role("button", name="Hint").first.click())
        page.wait_for_timeout(1600)

        def illegal():
            page.get_by_placeholder("e.g. diagonal").fill("diagonal")
            page.get_by_role("button", name="Send to harness").click()
        step("illegal move", illegal)
        caption("An illegal move is refused with a reason, for people and for models alike.")
        page.wait_for_timeout(2600)
        step("scroll to director", lambda: page.locator("#director").scroll_into_view_if_needed())
        caption("The Director reads how you play, narrates to your style, and can rebuild the game around you.")
        page.wait_for_timeout(2200)

        def personalise():
            page.get_by_label("Story theme").fill("a lighthouse keeper in a storm")
            page.get_by_role("button", name="Personalise this game for me").click()
            page.locator("#director a.btn.primary").wait_for(timeout=75000)
        step("personalise", personalise)
        caption("A personalised remix: new difficulty and a storyline, playtested before it is published.")
        page.wait_for_timeout(3400)
        mark("arcade + director")

        # 7. Evidence, stated honestly
        page.goto(BASE + "/learning")
        caption("Evidence. Same model with and without the harness, paired by seed.")
        page.wait_for_timeout(3600)
        step("learning block", lambda: page.locator("#learn-block").scroll_into_view_if_needed())
        caption("Learning across runs: the method, the held-out result, and what it does not show.")
        page.wait_for_timeout(4200)
        mark("learning")

        # 8. Close
        page.goto(BASE + "/harness")
        caption("Tools, memory, loop, guardrails. Seven small files, no game inside.")
        page.wait_for_timeout(3000)
        page.goto(BASE + "/games")
        caption("Drizzy · RTY Buildathon #2 · Track 01 · roadtoycmu")
        page.wait_for_timeout(3000)
        mark("end")

        context.close()
        browser.close()
    source = next(folder.glob("*.webm"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-t", "119",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-an", str(OUT)], check=True)
    shutil.rmtree(folder, ignore_errors=True)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)", flush=True)


if __name__ == "__main__":
    main()
