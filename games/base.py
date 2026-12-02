"""Adapter contract shared by all harness games."""

from abc import ABC, abstractmethod


class GameInterface(ABC):
    game_id: str
    critic_interval = 10

    @abstractmethod
    def get_state(self) -> dict:
        """Return a public snapshot independent of the live game."""

    @abstractmethod
    def legal_moves(self) -> list[str]:
        """Return legal moves, or an empty list once the run is over."""

    @abstractmethod
    def apply_move(self, move: str) -> dict:
        """Apply the move and return the outcome and score delta."""

    @abstractmethod
    def simulate_move(self, move: str) -> dict:
        """Return public lookahead without affecting live state or RNG."""

    def requires_simulation(self, move: str) -> bool:
        return False

    def checkpoint(self):
        """Return opaque adapter data needed to restore this turn."""
        from copy import deepcopy

        return deepcopy(vars(self))

    def restore(self, checkpoint) -> None:
        vars(self).clear()
        vars(self).update(checkpoint)

    def verify_result(self, before: dict, move: str, expected: dict, result: dict) -> str | None:
        if expected != result or result.get("new_state") != self.get_state():
            return "Reported outcome differs from the adapter's expected outcome."
        return None

    def stalled(self, before: dict, after: dict) -> bool:
        return False

    def rank_preview(self, preview: dict) -> float:
        return float(preview["reward_delta"])

    def preview_features(self, preview: dict) -> dict:
        """Optional named numeric features of a preview that a learner may reweight.

        Scale each feature so that a weight change of 1 is a small adjustment.
        Adapters that return {} keep their fixed rank_preview ordering.
        """
        return {}
