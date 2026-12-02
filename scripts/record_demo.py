"""Record the demo: one continuous, unedited browser session against a running Drizzy server.

    python3 scripts/record_demo.py http://127.0.0.1:8765

Everything on screen is the live app. Captions are an overlay added by this script.
Needs Playwright's Chromium and ffmpeg. Writes dashboard/static/demo.mp4.
"""

import os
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
    let saved = ''; try { saved = sessionStorage.getItem('demo-cap') || ''; } catch (error) { saved = ''; }
    bar.textContent = saved;
    bar.hidden = !bar.textContent;
    document.body.append(bar);
  };
  document.addEventListener('DOMContentLoaded', show);
  show();
})();
"""


MARKS = {}
VOICED = {}   # typed line -> (clip path, seconds); the voice reads each card line as it is typed
SPOKEN = []   # (seconds into the video, clip path)
B1 = [("A model alone can't play a game.", None), ("It guesses. It fumbles. It loses.", None),
      ("And it can't tell you if a game it wrote even works.", None)]
B2 = [("So we built it a harness.", None),
      ("Tools: legal moves and lookahead, never guesswork.", 0),
      ("Guardrails: illegal moves are stopped before they land.", 1),
      ("A verifier: every result is checked, and rolled back if wrong.", 2),
      ("Memory: a strategy note and lessons that outlive the run.", 3),
      ("A loop that catches its own errors and recovers.", 4)]
B4 = [("when there's ishaan,", None), ("you know there's more.", None)]
END = [("A harness for harnesses.", None)]
# (mark the line starts after, seconds after that mark, narration)
NARRATION = [
    ("beat 2", 1.2, "Here it is, live. Illegal moves are caught in red. Recovery fires. The strategy is rewritten."),
    ("coach", 0.3, "Ask the coach why, and it answers from the run's own events."),
    ("beat 4", 0.6, "Now describe any game. Say, a chef hopping across cooling lava, grabbing chili peppers as the volcano rises."),
    ("forged", 0.4, "The model writes it, guardrails check it, the harness playtests it. Volcano Chef, played by the very same loop."),
    ("arcade", 0.8, "You can play too, and the director personalises it to your style."),
    ("learning", 0.6, "And it learns. Plus three thousand eight hundred points, on seeds it never saw."),
]
MUSIC = ("aevalsrc='0.22*(sin(2*PI*110*t)+0.8*sin(2*PI*164.81*t)+0.7*sin(2*PI*220*t)+0.45*sin(2*PI*329.63*t)"
         "+0.3*sin(2*PI*277.18*t)*(0.5+0.5*sin(2*PI*0.05*t)))*(0.62+0.38*sin(2*PI*0.11*t))"
         "+0.10*sin(2*PI*55*t)*pow(abs(sin(PI*t*0.5)),8)':s=44100")


def speak(text, stem):
    """Narration clip. Uses an OpenAI voice when DEMO_TTS_KEY is set, else the system voice."""
    key = os.getenv("DEMO_TTS_KEY")
    if key:
        try:
            from openai import OpenAI

            clip = stem.with_suffix(".wav")
            with OpenAI(api_key=key).audio.speech.with_streaming_response.create(
                    model="gpt-4o-mini-tts", voice="ash", input=text, response_format="wav",
                    instructions="A confident, warm narrator for a short product film. Natural and unhurried, "
                                 "with a little dry wit. Not an announcer.") as response:
                response.stream_to_file(clip)
            return clip
        except Exception as error:
            print(f"voice model unavailable ({type(error).__name__}); using the system voice", flush=True)
    clip = stem.with_suffix(".aiff")
    done = subprocess.run(["say", "-v", "Daniel", "-r", "178", "-o", str(clip), text])
    return clip if done.returncode == 0 else None


def add_sound(silent, folder):
    """Narration with the system voice plus a synthesized music bed. No third-party audio."""
    duration = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     str(silent)], capture_output=True, text=True).stdout.strip())
    inputs, filters, labels = ["-i", str(silent), "-f", "lavfi", "-t", f"{duration:.2f}", "-i", MUSIC], [], []
    schedule = list(SPOKEN)
    for after, offset, text in NARRATION:
        if after in MARKS:
            clip = speak(text, folder / f"voice-{len(schedule)}")
            if clip is None:
                return False
            schedule.append((MARKS[after] + offset, clip))
    clips, free_from = 0, 0.0
    for at, clip in sorted(schedule, key=lambda item: item[0]):
        length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                       str(clip)], capture_output=True, text=True).stdout.strip() or 0)
        at = max(at, free_from)
        free_from = at + length + 0.25
        inputs += ["-i", str(clip)]
        filters.append(f"[{clips + 2}:a]aresample=44100,adelay={int(at * 1000)}:all=1,volume=1.6[v{clips}]")
        labels.append(f"[v{clips}]")
        clips += 1
    filters.append(f"[1:a]lowpass=f=1400,aecho=0.8:0.6:420:0.35,volume=0.55,afade=t=in:d=2,afade=t=out:st={duration - 3:.2f}:d=3[bed]")
    filters.append(f"[bed]{''.join(labels)}amix=inputs={clips + 1}:normalize=0:duration=first,alimiter=limit=0.9[a]")
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(filters),
                           "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest",
                           "-movflags", "+faststart", str(OUT)]).returncode == 0


def main():
    started = time.time()
    folder = Path(tempfile.mkdtemp(prefix="drizzy-demo-"))
    for index, (line, _) in enumerate(B1 + B2 + B4 + END):
        clip = speak(line, folder / f"card-{index}")
        if clip:
            seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                            str(clip)], capture_output=True, text=True).stdout.strip() or 0)
            VOICED[line] = (clip, seconds)
    print(f"voiced {len(VOICED)} card lines", flush=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 720},
                                      record_video_dir=str(folder), record_video_size={"width": 1280, "height": 720})
        context.add_init_script(CAPTION)
        page = context.new_page()
        page.set_default_timeout(15000)

        def caption(text):
            page.evaluate("""text => { try { sessionStorage.setItem('demo-cap', text); } catch (error) { /* opaque origin */ }
                const bar = document.getElementById('demo-cap'); if (bar) { bar.textContent = text; bar.hidden = !text; } }""", text)

        def scroll(top):
            page.evaluate("top => window.scrollTo({top, behavior: 'smooth'})", top)

        def step(label, action):
            try:
                action()
            except Exception as error:  # keep the take going; the log says what was skipped
                print(f"skipped {label}: {type(error).__name__}: {str(error)[:120]}", flush=True)

        def mark(label):
            MARKS[label] = time.time() - started
            print(f"{MARKS[label]:5.1f}s {label}", flush=True)

        def card(lines, chips=(), speed=36, hold=900, big=False, extra=""):
            """A black typewriter card. Each line may light one chip as it finishes typing."""
            page.goto("about:blank")
            page.set_content("""<!doctype html><html><head><style>
            html,body{margin:0;height:100%;background:#000;color:#eef2f8;font-family:"JetBrains Mono",ui-monospace,Menlo,monospace}
            body{display:grid;place-items:center}
            #wrap{width:1000px}
            #text{font-size:SIZEpx;line-height:1.55;min-height:260px;white-space:pre-wrap}
            #text .cur{display:inline-block;width:.55em;height:1.05em;background:#9adecc;vertical-align:-.18em;animation:b 1s steps(1) infinite}
            @keyframes b{50%{opacity:0}}
            #chips{display:flex;gap:12px;margin-top:34px;flex-wrap:wrap}
            #chips span{padding:10px 18px;border:1px solid #27323f;border-radius:10px;color:#56657a;font-size:17px;letter-spacing:.08em;text-transform:uppercase;transition:all .45s}
            #chips span.on{color:#0d211c;background:#9adecc;border-color:#9adecc;box-shadow:0 0 34px rgba(154,222,204,.55)}
            </style></head><body><div id="wrap"><div id="text"></div><div id="chips"></div>EXTRA</div></body></html>"""
                             .replace("SIZE", "44" if big else "30").replace("EXTRA", extra))
            timed, offset, begun = [], 0.15, time.time() - started
            for line, chip in lines:
                clip, seconds = VOICED.get(line, (None, len(line) * speed / 1000))
                timed.append([line, chip, max(14, seconds * 1000 / max(len(line), 1))])
                if clip:
                    SPOKEN.append((begun + offset, clip))
                offset += seconds + 0.42
            page.evaluate("""async ([lines, chips, speed]) => {
                const text = document.getElementById('text'), box = document.getElementById('chips');
                const nodes = chips.map(name => { const chip = document.createElement('span'); chip.textContent = name; box.append(chip); return chip; });
                const cur = document.createElement('span'); cur.className = 'cur'; text.append(cur);
                const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
                for (const [line, chip, pace] of lines) {
                  const until = performance.now() + pace * line.length;
                  for (let k = 0; k < line.length; k++) { cur.before(line[k]); await sleep(Math.max(0, (until - performance.now()) / (line.length - k) - 1)); }
                  if (chip !== null && nodes[chip]) nodes[chip].classList.add('on');
                  cur.before('\\n'); await sleep(420);
                }
            }""", [timed, list(chips), speed])
            page.wait_for_timeout(hold)

        # Beat 1 · black screen, typewriter
        caption("")
        card(B1, speed=40, hold=900, big=True)
        mark("beat 1")

        # Beat 2 · the harness parts light up as they are named
        card(B2, chips=("Tools", "Guardrails", "Verifier", "Memory", "Loop"), speed=24, hold=900)
        mark("beat 2")

        # Beat 3 · the proof shot: live 2048, error in red, recovery, strategy rewritten
        page.goto(BASE + "/play")
        page.wait_for_timeout(1300)
        caption("Live 2048. Three illegal proposals are caught in red.")
        step("error demo", lambda: page.locator("#proof").click())
        step("incident", lambda: page.locator("#incident a").first.wait_for(timeout=20000))
        caption("RECOVERY fires, linked to the error. The strategy note is rewritten on screen.")
        page.wait_for_timeout(3600)
        step("focus recovery", lambda: page.locator("#incident a").last.click())
        page.wait_for_timeout(3000)
        step("stop", lambda: page.locator("#stop").click())
        page.wait_for_timeout(700)

        def ask():
            page.locator("#chat-text").click()
            page.keyboard.type("Why were the first moves rejected?", delay=16)
            page.keyboard.press("Enter")
        step("ask coach", ask)
        mark("coach")
        caption("Ask the Coach why. It answers from this run's events and links the one that matters.")
        step("coach reply", lambda: page.locator("#thread li", has_text="Coach · model").last.wait_for(timeout=20000))
        page.wait_for_timeout(3000)
        mark("beat 3")

        # Beat 4 · hard cut to black, slow typewriter
        caption("")
        card(B4, speed=82, hold=1500, big=True)
        mark("beat 4")

        # Beat 5 · the reveal: the harness builds a game, plays it, lets you play, and learns
        page.goto(BASE + "/forge")
        caption("The reveal: describe a game, and the harness builds it.")
        page.wait_for_timeout(700)
        page.locator("#prompt").click()
        page.keyboard.type("Volcano Chef: on a 6x6 grid you are a chef hopping up, down, left or right across cooling lava rock "
                           "to grab chili peppers worth 10 points each. Every 4 moves the lava rises and swallows the lowest "
                           "remaining row. Standing in lava ends the run. New peppers keep appearing. Show the chef as C, "
                           "peppers as *, lava as ~. Cap at 40 moves.", delay=9)
        page.locator("#build").click()
        caption("The model writes it. Guardrails check the code. The harness playtests three full games.")
        step("forge result", lambda: page.locator("#result a.btn.primary").wait_for(timeout=45000))
        mark("forged")
        page.wait_for_timeout(900)
        scroll(520)
        page.wait_for_timeout(1800)
        step("open forged game", lambda: page.locator("#result a.btn.primary").click())
        page.wait_for_timeout(1000)
        caption("A game that did not exist a minute ago, played by the same loop. No change to the harness.")
        step("run forged", lambda: page.locator("#start").click())
        page.wait_for_timeout(5600)
        page.goto(BASE + "/arcade?game=2048")
        mark("arcade")
        page.wait_for_timeout(1300)
        caption("You can play too, behind the same guardrails. The Director narrates and personalises to your style.")
        for key in ("ArrowLeft", "ArrowDown", "ArrowLeft", "ArrowDown", "ArrowRight", "ArrowDown"):
            page.keyboard.press(key)
            page.wait_for_timeout(330)
        step("hint", lambda: page.get_by_role("button", name="Hint").first.click())
        page.wait_for_timeout(900)
        step("scroll to director", lambda: page.locator("#director").scroll_into_view_if_needed())
        page.wait_for_timeout(3600)
        page.goto(BASE + "/learning")
        mark("learning")
        page.wait_for_timeout(600)
        step("chart", lambda: page.locator("#pilot-chart").scroll_into_view_if_needed())
        caption("And it learns: two gated promotions, +3,825 points on 200 held-out seeds.")
        page.wait_for_timeout(1900)

        def hover():
            box = page.locator("#pilot-chart svg").bounding_box()
            for part in (.25, .45, .65, .85):
                page.mouse.move(box["x"] + box["width"] * part, box["y"] + box["height"] * .5, steps=12)
                page.wait_for_timeout(700)
        step("hover chart", hover)
        page.wait_for_timeout(2400)
        mark("beat 5")

        # Beat 6 · end card
        caption("")
        table = """<table style="margin-top:30px;border-collapse:collapse;font-size:19px;color:#c8d3e0;animation:f 1.2s 1.6s both">
        <tr style="color:#7f8ea3;font-size:14px;letter-spacing:.1em;text-transform:uppercase"><td style="padding:6px 40px 6px 0">2048 · 10 paired seeds</td><td style="padding:6px 30px">Score</td><td>Illegal</td></tr>
        <tr><td style="padding:6px 40px 6px 0">Model alone</td><td style="padding:6px 30px">78.0</td><td>5</td></tr>
        <tr style="color:#9adecc"><td style="padding:6px 40px 6px 0">Model + harness</td><td style="padding:6px 30px">105.6</td><td>0</td></tr>
        <tr><td style="padding:14px 40px 6px 0">Learning, 200 held-out seeds</td><td colspan="2" style="padding:14px 30px 6px;color:#9adecc">5,433 → 9,258</td></tr>
        </table><p style="margin-top:30px;color:#ffb454;font-size:20px;animation:f 1s 3.4s both">chess drops in next.</p>
        <p style="margin-top:22px;color:#56657a;font-size:15px;animation:f 1s 4.6s both">Drizzy · Ishaan Bansal · RTY Buildathon #2 · roadtoycmu</p>
        <style>@keyframes f{from{opacity:0;transform:translateY(8px)}to{opacity:1}}</style>"""
        card(END, speed=60, hold=7200, big=True, extra=table)
        mark("end")

        context.close()
        browser.close()
    source = next(folder.glob("*.webm"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    silent = folder / "silent.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-t", "119",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-an", str(silent)], check=True)
    if not add_sound(silent, folder):
        print("sound step failed; writing the silent cut", flush=True)
        shutil.copy(silent, OUT)
    shutil.rmtree(folder, ignore_errors=True)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)", flush=True)


if __name__ == "__main__":
    main()
