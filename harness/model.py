"""Game-independent OpenAI-compatible decision provider."""

import json
import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv
from openai import OpenAI, OpenAIError


class ModelPolicy:
    def __init__(self):
        load_dotenv()
        source = dotenv_values(Path.home() / ".env")
        key = os.getenv("HARNESS_API_KEY") or os.getenv("GEMINI_API_KEY") or source.get("GEMINI_API_KEY")
        if not key:
            raise ValueError("Set HARNESS_API_KEY or GEMINI_API_KEY to use --model.")
        self.model = os.getenv("HARNESS_MODEL") or "gemini-flash-latest"
        base = os.getenv("HARNESS_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta/openai/"
        self.client = OpenAI(api_key=key, base_url=base, timeout=20, max_retries=0)

    def request(self, instruction, context):
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": instruction},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
            temperature=0,
        )
        return (response.choices[0].message.content or "").strip()

    def __call__(self, state, moves, tools):
        previews = {move: tools.simulate_move(move) for move in moves}
        try:
            return self.request(
                tools.skill + "\nChoose one move from the legal moves. Return the exact move only.",
                {"state": state, "moves": moves, "previews": previews, "lessons": tools.lessons},
            )
        except OpenAIError as error:
            tools.emit("MODEL_UNAVAILABLE", hint=type(error).__name__ + ". Using ranked tool previews.")
            return max(previews, key=lambda move: tools.game.rank_preview(previews[move]))

    def critique(self, prompt, memory, *, before, after):
        try:
            return self.request(
                memory.skill + "\n" + prompt + "\nReturn just the strategy note.",
                {"note": memory.note, "lessons": memory.lessons, "before": before,
                 "after": after, "recent": memory.rolling_summary},
            )
        except OpenAIError:
            return ""
