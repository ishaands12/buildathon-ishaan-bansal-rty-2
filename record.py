"""Record four browser scenes and stitch a two-minute Drizzy demo."""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
VIDEO = ROOT / "video"
SIZE = {"width": 1280, "height": 720}
DURATION = 120


@contextmanager
def local_server(notes):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    address = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "dashboard.server:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT, env={**os.environ, "DRIZZY_NOTES_DIR": str(notes)},
    )
    try:
        for _ in range(50):
            try:
                with urlopen(address + "/api/games", timeout=1) as reply:
                    if reply.status == 200:
                        break
            except URLError:
                if process.poll() is not None:
                    raise RuntimeError("Dashboard server exited during startup.")
                time.sleep(0.15)
        else:
            raise RuntimeError("Dashboard did not start.")
        yield address
    finally:
        process.terminate()
        try:
            process.wait(timeout=12)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], check=True)


def encode(source, output, seconds, *input_options):
    ffmpeg(*input_options, "-i", source, "-t", seconds,
           "-vf", f"scale=1280:720,setsar=1,fps=24,tpad=stop_mode=clone:stop_duration={seconds}",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
           "-pix_fmt", "yuv420p", output)


def card(browser, directory, name, seconds, data=None):
    page = browser.new_page(viewport=SIZE)
    page.goto((VIDEO / f"{name}.html").as_uri())
    if data:
        page.evaluate("data => window.showResults(data)", data)
    frames = directory / name
    frames.mkdir()
    fps = 12
    if name == "endcard":
        still = frames / "end.png"
        page.screenshot(path=still)
        output = directory / f"{name}.mp4"
        encode(still, output, seconds, "-loop", "1", "-framerate", "24")
    else:
        for frame in range(seconds * fps):
            page.evaluate("second => window.seek(second)", frame / fps)
            page.screenshot(path=frames / f"{frame:05d}.png", animations="disabled")
        output = directory / f"{name}.mp4"
        encode(frames / "%05d.png", output, seconds, "-framerate", str(fps))
    page.close()
    return output


def proof(page):
    page.locator("#proof").click()
    expect(page.locator('#incident a').first).to_contain_text("Error")
    expect(page.locator('#incident a').last).to_contain_text("Recovery")
    expect(page.locator("#note")).to_contain_text("Recheck legal moves")
    expect(page.locator("#note")).to_be_in_viewport(ratio=0.8)
    expect(page.locator('[data-kind="ERROR"]').first).to_contain_text("ILLEGAL_MOVE")
    expect(page.locator("#status")).to_have_text("Finished", timeout=27000)
    expect(page.locator("#score")).to_have_text("5280")


def reveal(page):
    expect(page.locator("#score")).to_have_text("5280")
    page.add_style_tag(content="""
        .bar{position:relative}
        .bar::after{position:absolute;left:0;right:0;bottom:-1px;height:2px;content:"";
          background:linear-gradient(90deg,transparent,#d0f882,transparent);
          animation:flow 3s ease-in-out infinite}
        @keyframes flow{from{transform:translateX(-25%);opacity:.1}
          50%{opacity:1}to{transform:translateX(25%);opacity:.1}}
    """)
    page.wait_for_timeout(5300)
    page.locator("#game").select_option("wordle")
    page.locator("#start").click()
    expect(page.locator("[data-kind=RUN_START]")).to_contain_text("wordle")
    expect(page.locator('#board .letter[data-mark="green"]').first).to_be_visible()
    expect(page.locator("#board-title")).to_contain_text("0 candidates left")


def live(browser, directory, address, name, seconds, action):
    context = browser.new_context(viewport=SIZE, record_video_dir=directory / "capture", record_video_size=SIZE)
    page = context.new_page()
    started = time.monotonic()
    page.goto(address + "/play")
    expect(page.locator("#game option")).to_have_count(5)
    if name == "proof":
        expect(page.locator("#status")).to_have_text("Connected")
        page.wait_for_timeout(700)
    try:
        action(page)
        remaining = seconds - (time.monotonic() - started)
        if remaining > 0:
            page.wait_for_timeout(int(remaining * 1000))
        video = page.video
    finally:
        context.close()
    output = directory / f"{name}.mp4"
    encode(video.path(), output, seconds)
    return output


def verify(path):
    result = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_name,width,height", "-of", "json", str(path),
    ])
    metadata = json.loads(result)
    duration = float(metadata["format"]["duration"])
    stream = metadata["streams"][0]
    if abs(duration - DURATION) > 0.12 or (stream["width"], stream["height"]) != (1280, 720):
        raise RuntimeError(f"Unexpected demo video metadata: {metadata}")
    print(f"Verified {path} · {duration:.2f}s · 1280×720 · {stream['codec_name']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "out" / "final.mp4")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    if args.verify_only:
        verify(output)
        return
    acceptance = (ROOT / ".planning" / "ACCEPTANCE.md").read_text(encoding="utf-8")
    if any(line.startswith("- [ ]") for line in acceptance.splitlines()):
        raise RuntimeError("Run every acceptance check before recording.")
    stats = json.loads((ROOT / "evals" / "results.json").read_text(encoding="utf-8"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix="record-") as temporary:
        directory = Path(temporary)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            print("Rendering the typewriter intro, tagline, and results card.", flush=True)
            intro = card(browser, directory, "intro", 45)
            tagline = card(browser, directory, "tagline", 10)
            ending = card(browser, directory, "endcard", 15, stats)
            print("Capturing the real WebSocket dashboard and the Wordle switch.", flush=True)
            with local_server(directory / "notes") as address:
                run = live(browser, directory, address, "proof", 30, proof)
                switch = live(browser, directory, address, "reveal", 20, reveal)
            browser.close()
        manifest = directory / "clips.txt"
        manifest.write_text("".join(
            f"file '{segment.name}'\n" for segment in (intro, run, tagline, switch, ending)
        ), encoding="utf-8")
        combined = directory / "final.mp4"
        ffmpeg("-f", "concat", "-safe", "0", "-i", manifest, "-c", "copy",
               "-movflags", "+faststart", combined)
        verify(combined)
        combined.replace(output)
    print(f"Saved {output}", flush=True)


if __name__ == "__main__":
    main()
