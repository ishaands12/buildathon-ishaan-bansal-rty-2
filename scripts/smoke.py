"""Verify the configured model and a real Uvicorn HTTP response."""

import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from dotenv import dotenv_values
from openai import OpenAI


def main():
    source = dotenv_values(Path.home() / ".env")
    key = os.getenv("HARNESS_API_KEY") or os.getenv("GEMINI_API_KEY") or source.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("Set HARNESS_API_KEY for the provider smoke test.")
    base = os.getenv("HARNESS_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    model = os.getenv("HARNESS_MODEL", "gemini-flash-latest")
    client = OpenAI(api_key=key, base_url=base, timeout=20, max_retries=0)
    response = client.chat.completions.create(
        model=model, messages=[{"role": "user", "content": "Reply with the word READY."}]
    )
    assert response.choices[0].message.content
    print(f"Provider returned text ({response.model}).", flush=True)

    server = subprocess.Popen([
        sys.executable, "-m", "uvicorn", "dashboard.server:app",
        "--host", "127.0.0.1", "--port", "8765",
    ])
    try:
        for _ in range(30):
            try:
                with urlopen("http://127.0.0.1:8765/", timeout=1) as result:
                    assert result.status == 200
                    print("Uvicorn served the Phase 0 hello page.")
                    return
            except URLError:
                if server.poll() is not None:
                    raise RuntimeError("Uvicorn exited before the hello page was available.")
                time.sleep(0.2)
        raise RuntimeError("Uvicorn did not start in time.")
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    main()
