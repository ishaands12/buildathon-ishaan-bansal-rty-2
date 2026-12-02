"""Turn-local evidence that a risky move was simulated."""

from dataclasses import dataclass, field


@dataclass
class Guardrails:
    simulated: set = field(default_factory=set)

    def requires_preview(self, game, move):
        return game.requires_simulation(move) and move not in self.simulated
