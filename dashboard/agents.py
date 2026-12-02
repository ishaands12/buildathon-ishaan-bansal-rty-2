"""Model-backed roles around the harness: Player, Coach, and the Director.

None of this lives in harness/. The Player only proposes; the unchanged loop
still gates, verifies, and recovers. The Coach rewrites the strategy note,
saves a lesson for the next run, and answers questions from run events only.
The Director personalises narration and difficulty from how a person plays.
"""

import json
import os
import re
import time

from fastapi import APIRouter, HTTPException
from openai import OpenAIError
from pydantic import BaseModel, ConfigDict, Field

from games.forge import complete
from harness.model import ModelPolicy

MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-latest"]
INCIDENTS = {"ERROR", "VERIFY_FAIL", "STRATEGY", "RECOVERY", "RUN_END", "POLICY_DECISION",
             "LESSON_SAVED", "MODEL_MOVE", "MODEL_BUDGET", "MODEL_UNAVAILABLE", "CRITIC"}
_configured = None


def configured():
    """True when a model key is available on this server."""
    global _configured
    if _configured is None:
        try:
            ModelPolicy()
            _configured = True
        except ValueError:
            _configured = False
    return _configured


class Brain(ModelPolicy):
    """One model client with fallback across model ids."""

    def __init__(self):
        super().__init__()
        self.client = self.client.with_options(timeout=14, max_retries=0)
        chosen = os.getenv("HARNESS_MODEL")
        gemini = "generativelanguage" in str(self.client.base_url)
        self.models = [chosen] if chosen else (MODELS if gemini else [self.model])

    def request(self, instruction, context, *, tokens=400):
        last = None
        for pause in (0, 1.5):
            time.sleep(pause)
            for model in self.models:
                try:
                    text = complete(self.client, model, tokens=tokens, temperature=0.3, messages=[
                        {"role": "system", "content": instruction},
                        {"role": "user", "content": json.dumps(context, ensure_ascii=False)[:14000]}])
                    self.model = model
                    return text.strip()
                except OpenAIError as error:
                    last = error
        raise last


def parse_json(text):
    match = re.search(r"\{.*\}", text or "", re.S)
    try:
        data = json.loads(match.group(0)) if match else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def compact(value, limit=420):
    text = json.dumps(value, ensure_ascii=False)
    return value if len(text) <= limit else text[:limit] + "…"


class LivePlayer:
    """The model proposes each move from the skill, the strategy note, lessons, and tool previews."""

    def __init__(self, brain, events, max_calls=30):
        self.brain, self.events, self.max_calls = brain, events, max_calls
        self.calls = 0
        self.warned = False

    def __call__(self, state, moves, tools):
        previews = {move: tools.simulate_move(move) for move in moves}
        ranked = sorted(moves, key=lambda move: tools.game.rank_preview(previews[move]), reverse=True)
        if self.calls >= self.max_calls:
            if not self.warned:
                self.warned = True
                self.events.emit("MODEL_BUDGET", hint=f"Model call budget of {self.max_calls} reached. "
                                 "Ranked lookahead plays the rest of this run.")
            return ranked[0]
        self.calls += 1
        try:
            reply = self.brain.request(
                tools.skill + "\nYou are the Player. Read the strategy note and lessons, compare the previews, "
                "and choose exactly one move from legal_moves. Reply as JSON only: "
                '{"move": "<exact legal move>", "why": "<at most 16 words>"}',
                {"state": state, "strategy_note": state.get("strategy_note", ""), "lessons": tools.lessons,
                 "legal_moves": moves[:60], "harness_ranking": ranked[:5],
                 "previews": {move: compact(previews[move]) for move in ranked[:12]}})
        except OpenAIError as error:
            self.events.emit("MODEL_UNAVAILABLE", hint=type(error).__name__ + ". Using ranked tool previews.")
            return ranked[0]
        data = parse_json(reply)
        move = str(data.get("move", reply)).strip()[:80]
        why = str(data.get("why", "")).strip()[:160]
        agrees = "matches" if move == ranked[0] else "differs from"
        event = self.events.emit("MODEL_MOVE", move=move, model=self.brain.model,
                                 hint=f"{self.brain.model} proposes {move}. {why} ({agrees} the harness's top-ranked preview)")
        if self.calls <= 3 or self.calls % 6 == 0:
            self.events.say("Player · model", f"I'll play {move}. {why}", event["id"])
        return move

    def critique(self, prompt, memory, *, before, after):
        if self.calls >= self.max_calls:
            return ""
        self.calls += 1
        try:
            note = self.brain.request(
                memory.skill + "\n" + prompt + "\nYou are the Coach. Reply with the strategy note only, at most 40 words.",
                {"note": memory.note, "lessons": memory.lessons, "before": before, "after": after,
                 "recent": memory.rolling_summary})
        except OpenAIError:
            return ""
        note = " ".join(note.split())[:400]
        if note:
            self.events.say("Coach · model", "Strategy review: " + note, self.events.history[-1]["id"])
        return note


def write_lesson(brain, game, end, note):
    """One model-written lesson for the next run, grounded in the final result."""
    text = brain.request(
        "You are the Coach of a game-playing agent. In one sentence of at most 22 words, state one concrete "
        "lesson for the next game, based only on this result. No preamble.",
        {"game": game, "final_state": compact(end.get("state", {}), 900), "rejected_moves": end.get("rejected_moves"),
         "recoveries": end.get("recoveries"), "finished": end.get("terminal"), "strategy_note": note})
    return " ".join(text.split())[:220]


def coach_reply(brain, events, question, thread):
    """Answer a collaborator from run events only. Returns (reply, event_id or None)."""
    rows = [event for event in events if event["type"] in INCIDENTS][-34:]
    scores = [event for event in events if event["type"] == "SCORE"]
    rows += scores[:: max(1, len(scores) // 6)][-6:]
    listing = [dict(id=event["id"], type=event["type"],
                    text=str(event.get("hint") or event.get("note") or event.get("move") or "")[:160],
                    score=event.get("state", {}).get("score") if isinstance(event.get("state"), dict) else None)
               for event in sorted(rows, key=lambda event: event["id"])]
    reply = brain.request(
        "You are the Coach for an agent harness that plays games. Answer the collaborator using only the run "
        "events provided. If the events do not contain the answer, say you cannot tell from this run. Do not "
        "invent moves, scores, or causes. At most 60 words. Reply as JSON only: "
        '{"reply": "<answer>", "event_id": <id of the single most relevant listed event, or null>}',
        {"question": question[:800], "events": listing, "earlier_messages": thread[-6:],
         "counts": {kind: sum(event["type"] == kind for event in events)
                    for kind in ("ERROR", "VERIFY_FAIL", "RECOVERY", "STRATEGY", "MOVE_VERIFIED", "MODEL_MOVE")}})
    data = parse_json(reply)
    text = str(data.get("reply") or reply).strip()[:600]
    event_id = data.get("event_id")
    valid = {event["id"] for event in events}
    return text, event_id if isinstance(event_id, int) and event_id in valid else None


# ---------------------------------------------------------------- Director

class Profile(BaseModel):
    """How one person plays. Game behaviour only: no identity, no personal traits."""
    model_config = ConfigDict(extra="forbid")
    games: int = Field(0, ge=0, le=100000)
    wins: int = Field(0, ge=0, le=100000)
    moves: int = Field(0, ge=0, le=10000000)
    hints: int = Field(0, ge=0, le=10000000)
    agent_moves: int = Field(0, ge=0, le=10000000)
    rejected: int = Field(0, ge=0, le=10000000)
    scores: list[float] = Field(default_factory=list, max_length=12)


class NarrateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    game: str = Field(max_length=80)
    kind: str = Field(max_length=20)
    move: str | None = Field(None, max_length=80)
    state: dict
    profile: Profile
    story: list[str] = Field(default_factory=list, max_length=8)


class PersonaliseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    game: str = Field(max_length=80)
    profile: Profile
    theme: str = Field("", max_length=80)


def play_style(profile):
    """A transparent, rule-based read of play style. Returns (label, reasons, difficulty)."""
    moves = max(profile.moves, 1)
    hint_rate, agent_rate, reject_rate = profile.hints / moves, profile.agent_moves / moves, profile.rejected / moves
    win_rate = profile.wins / profile.games if profile.games else None
    if profile.moves < 4:
        label = "Newcomer"
    elif agent_rate >= 0.4:
        label = "Delegator"
    elif hint_rate >= 0.3:
        label = "Careful planner"
    elif reject_rate >= 0.12:
        label = "Rule tester"
    else:
        label = "Improviser"
    reasons = [f"{profile.moves} moves across {profile.games} finished games",
               f"hints on {hint_rate:.0%} of moves", f"agent played {agent_rate:.0%} of moves",
               f"{profile.rejected} moves rejected by the guardrails"]
    if win_rate is None or profile.games < 2:
        difficulty = "keep"
    elif win_rate >= 0.6:
        difficulty = "harder"
    elif win_rate <= 0.25:
        difficulty = "easier"
    else:
        difficulty = "keep"
    if win_rate is not None:
        reasons.append(f"won {profile.wins} of {profile.games}")
    return label, reasons, difficulty


STYLE_BRIEF = {
    "Newcomer": "Keep the rules easy to read and make the first moves forgiving.",
    "Delegator": "Keep turns short and make each choice visibly matter, so playing by hand is tempting.",
    "Careful planner": "Reward planning two or three moves ahead with a visible bonus.",
    "Rule tester": "Add one clearly explained special move or exception to explore.",
    "Improviser": "Offer bold, high-risk moves with a larger reward next to safe ones.",
}
DIFFICULTY_BRIEF = {
    "harder": "This player wins most games, so raise the difficulty: a larger grid, a tighter move cap, or a stronger opponent.",
    "easier": "This player rarely wins, so lower the difficulty: a smaller grid, a more generous cap, or a weaker opponent.",
    "keep": "Keep the difficulty about the same.",
}


def remix_brief(profile, theme):
    label, _, difficulty = play_style(profile)
    theme = " ".join(theme.split()) or "an expedition that unfolds as the score grows"
    return (f"Personalise this game for a player whose style is '{label}'. {STYLE_BRIEF[label]} "
            f"{DIFFICULTY_BRIEF[difficulty]} Give it a storyline about {theme}: the status sentence must "
            "narrate the story and change with progress, with at least five distinct story beats from opening "
            "to ending, and different endings for a strong and a weak result. Name the game after the story.")


def build_router(games, start_remix):
    """Director endpoints. start_remix(game_id, prompt) starts a forge job and returns its id."""
    router = APIRouter(prefix="/api/v1/director", tags=["director"])

    @router.post("/style")
    def style(profile: Profile):
        label, reasons, difficulty = play_style(profile)
        return dict(style=label, reasons=reasons, difficulty=difficulty, model=configured())

    @router.post("/narrate")
    def narrate(request: NarrateRequest):
        """One short story beat for the current moment, shaped by the player's style."""
        if request.game not in games:
            raise HTTPException(404, "Unknown game")
        if not configured():
            raise HTTPException(503, "No model is configured on this server.")
        label, _, _ = play_style(request.profile)
        try:
            beat = Brain().request(
                "You are the Director of a small game. Write the next story beat for this exact moment in at most "
                "32 words, second person, present tense. Build on the earlier beats. Match the tone to the "
                "player's style. Describe only what the state shows; never invent scores or outcomes. "
                "No personal details about the player. Plain text only.",
                {"game": request.game, "moment": request.kind, "move": request.move,
                 "state": compact(request.state, 1500), "player_style": label, "earlier_beats": request.story},
                tokens=120)
        except OpenAIError as error:
            raise HTTPException(503, "The model provider is unavailable. Try again shortly.") from error
        return dict(beat=" ".join(beat.split())[:320], style=label)

    @router.post("/personalise", status_code=202)
    async def personalise(request: PersonaliseRequest):
        """Remix a game through the Forge for this player's style and difficulty, with a storyline."""
        if request.game not in games:
            raise HTTPException(404, "Unknown game")
        label, reasons, difficulty = play_style(request.profile)
        brief = remix_brief(request.profile, request.theme)
        job = await start_remix(request.game, brief)
        return dict(id=job["id"], style=label, difficulty=difficulty, reasons=reasons, brief=brief)

    return router
