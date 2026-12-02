"""Compose quests from rooms, keys, locked paths, and hazard costs."""

from collections import deque

from pydantic import BaseModel, ConfigDict, Field, model_validator

from games.base import GameInterface


class Room(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str | None = Field(None, max_length=24)
    cost: int = Field(0, ge=0, le=8)
    paths: dict[str, str | None] = Field(max_length=8)


class Blueprint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=64)
    start: str
    exit: str
    energy: int = Field(9, ge=1, le=30)
    required_keys: list[str] = Field(default_factory=list, max_length=5)
    rooms: dict[str, Room] = Field(min_length=2, max_length=16)

    @model_validator(mode="after")
    def validate_graph(self):
        if self.start == self.exit or self.start not in self.rooms or self.exit not in self.rooms:
            raise ValueError("The start and exit must be distinct rooms in the blueprint.")
        keys = {room.key for room in self.rooms.values() if room.key is not None}
        if len(keys) > 5:
            raise ValueError("Use at most five distinct keys.")
        if not set(self.required_keys) <= keys:
            raise ValueError("Exit objectives must reference available keys.")
        for name, room in self.rooms.items():
            if not 1 <= len(name) <= 32 or any(
                target not in self.rooms or (key is not None and key not in keys)
                for target, key in room.paths.items()
            ):
                raise ValueError("Paths must reference known rooms and available keys.")
        return self


DEFAULT_QUEST = Blueprint.model_validate({
    "title": "The Lantern Archive", "start": "Courtyard", "exit": "Observatory",
    "required_keys": ["brass", "silver"],
    "rooms": {
        "Courtyard": {"paths": {"Library": None, "Floodgate": None}},
        "Library": {"key": "brass", "paths": {"Courtyard": None, "Vault": "brass"}},
        "Floodgate": {"cost": 3, "paths": {"Courtyard": None, "Vault": "brass"}},
        "Vault": {"key": "silver", "paths": {"Balcony": "silver", "Library": None}},
        "Balcony": {"cost": 1, "paths": {"Observatory": "silver"}},
        "Observatory": {"paths": {}},
    },
})


def shortest(configuration, position, keys, energy):
    queue = deque([(position, frozenset(keys), energy, 0)])
    visited = set()
    while queue:
        place, held, left, distance = queue.popleft()
        state = (place, held, left)
        if state in visited or left <= 0:
            continue
        visited.add(state)
        if place == configuration.exit and set(configuration.required_keys) <= held:
            return distance
        for target, required in configuration.rooms[place].paths.items():
            if (required is None or required in held) and (
                target != configuration.exit or set(configuration.required_keys) <= held
            ):
                room = configuration.rooms[target]
                found = held | {room.key} if room.key else held
                queue.append((target, found, left-room.cost, distance+1))
    return None


class Quest(GameInterface):
    game_id = "quest"
    step_budget = 40

    def __init__(self, seed=0, blueprint=None):
        self.blueprint = blueprint or DEFAULT_QUEST
        self.position = self.blueprint.start
        self.energy = self.blueprint.energy
        key = self.blueprint.rooms[self.position].key
        self.keys = {key} if key else set()
        self.move_count = 0

    def get_state(self):
        won = self.position == self.blueprint.exit and self.energy > 0
        return dict(game=self.game_id, title=self.blueprint.title, room=self.position,
                    rooms=list(self.blueprint.rooms), links=self.legal_moves(), energy=self.energy,
                    keys=sorted(self.keys), objectives=self.blueprint.required_keys,
                    won=won, score=100*won + 10*len(self.keys),
                    move_count=self.move_count)

    def legal_moves(self):
        if self.position == self.blueprint.exit or self.energy <= 0:
            return []
        return [name for name, key in self.blueprint.rooms[self.position].paths.items()
                if (key is None or key in self.keys) and (
                    name != self.blueprint.exit or set(self.blueprint.required_keys) <= self.keys
                )]

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Choose an unlocked adjacent room.")
        room = self.blueprint.rooms[move]
        keys = self.keys | {room.key} if room.key else self.keys
        energy = max(0, self.energy-room.cost)
        won = move == self.blueprint.exit and energy > 0
        gain = 100*won + 10*(len(keys)-len(self.keys))
        return dict(resulting_state=dict(room=move, keys=sorted(keys), energy=energy),
                    reward_delta=gain, distance=shortest(self.blueprint, move, keys, energy))

    def apply_move(self, move):
        preview = self.simulate_move(move)
        state = preview["resulting_state"]
        self.position, self.keys, self.energy = state["room"], set(state["keys"]), state["energy"]
        self.move_count += 1
        return dict(ok=True, new_state=self.get_state(), reward_delta=preview["reward_delta"])

    def rank_preview(self, preview):
        distance = preview["distance"]
        return -1000 if distance is None else -10*distance + preview["resulting_state"]["energy"] / 100
