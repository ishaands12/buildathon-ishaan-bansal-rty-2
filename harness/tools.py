"""Five tools with a stable schema across game adapters."""

from harness.guardrails import Guardrails
from harness.verifier import apply_verified


def tool_error(kind, hint):
    return {"ok": False, "error": {"type": kind, "hint": hint}}


class Tools:
    def __init__(self, game, strategy_note="", events=None, *, memory=None, verify=False, corrupt_once=False):
        self.game = game
        self.strategy_note = strategy_note
        self.events = events
        self.memory = memory
        self.guardrails = Guardrails() if verify else None
        self.corrupt_once = corrupt_once

    def emit(self, kind, **payload):
        if self.events is not None:
            return self.events.emit(kind, **payload)
        return None

    def get_state(self):
        self.emit("TOOL_CALL", tool="get_state")
        return {**self.game.get_state(), "strategy_note": self.strategy_note}

    def legal_moves(self):
        self.emit("TOOL_CALL", tool="legal_moves")
        return {"moves": self.game.legal_moves()}

    def apply_move(self, move):
        self.emit("TOOL_CALL", tool="apply_move", move=move)
        if move not in self.game.legal_moves():
            return tool_error("ILLEGAL_MOVE", "Choose a move returned by legal_moves.")
        if self.guardrails:
            if self.guardrails.requires_preview(self.game, move):
                return tool_error("SIMULATION_REQUIRED", "Call simulate_move before applying this move.")
            result, error = apply_verified(self.game, move, corrupt=self.corrupt_once)
            self.corrupt_once = False
            if error:
                return tool_error("VERIFY_FAIL", error)
            self.guardrails.simulated.clear()
            self.emit("MOVE_VERIFIED", move=move, hint="State and score delta verified.")
        else:
            result = self.game.apply_move(move)
        return {**result, "new_state": {**result["new_state"], "strategy_note": self.strategy_note}}

    def simulate_move(self, move):
        self.emit("TOOL_CALL", tool="simulate_move", move=move)
        if move not in self.game.legal_moves():
            return tool_error("ILLEGAL_MOVE", "Choose a move returned by legal_moves.")
        preview = self.game.simulate_move(move)
        if self.guardrails:
            self.guardrails.simulated.add(move)
        self.emit("LOOKAHEAD", move=move, preview=preview)
        return preview

    def update_strategy(self, note):
        self.emit("TOOL_CALL", tool="update_strategy")
        if not isinstance(note, str) or not note.strip() or len(note) > 2048:
            return tool_error("INVALID_NOTE", "Use a nonempty short strategy note.")
        note = note.strip()
        changed = note != self.strategy_note
        if self.memory:
            self.memory.save(note)
        self.strategy_note = note
        event = self.emit("STRATEGY", note=note, changed=changed)
        return {"ok": True, "strategy_note": note, "event_id": event["id"] if event else None}
