from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 40

    def __init__(self, seed=0):
        self.seed = seed
        self.rng = random.Random(seed)
        self.grid = [[0 for _ in range(5)] for _ in range(5)]
        self.move_count = 0
        self.status = "Turn off all the lights."
        self._generate_puzzle()

    def _toggle(self, grid, r, c):
        for dr, dc in [(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < 5 and 0 <= nc < 5:
                grid[nr][nc] = 1 - grid[nr][nc]

    def _generate_puzzle(self):
        num_presses = self.rng.randint(3, 8)
        for _ in range(num_presses):
            r = self.rng.randint(0, 4)
            c = self.rng.randint(0, 4)
            self._toggle(self.grid, r, c)
        while all(cell == 0 for row in self.grid for cell in row):
            r = self.rng.randint(0, 4)
            c = self.rng.randint(0, 4)
            self._toggle(self.grid, r, c)

    def _score(self):
        lit = sum(cell for row in self.grid for cell in row)
        return 25 - lit

    def get_state(self):
        return {
            "game": self.game_id,
            "grid": copy.deepcopy(self.grid),
            "score": self._score(),
            "move_count": self.move_count,
            "status": self.status
        }

    def legal_moves(self):
        if self.move_count >= self.step_budget or self._score() == 25:
            return []
        moves = []
        for r in range(5):
            for c in range(5):
                moves.append(f"{r},{c}")
        return moves

    def _parse_move(self, move):
        parts = move.split(",")
        if len(parts) != 2:
            raise ValueError("Invalid move format")
        r, c = int(parts[0]), int(parts[1])
        if not (0 <= r < 5 and 0 <= c < 5):
            raise ValueError("Coordinates out of bounds")
        return r, c

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")
        r, c = self._parse_move(move)
        old_score = self._score()
        self._toggle(self.grid, r, c)
        self.move_count += 1
        new_score = self._score()
        reward_delta = new_score - old_score

        if new_score == 25:
            self.status = "You win! All lights are off."
        elif self.move_count >= self.step_budget:
            self.status = "Game over. Step budget reached."
        else:
            self.status = f"Moved to {r},{c}."

        return {
            "ok": True,
            "new_state": self.get_state(),
            "reward_delta": reward_delta
        }

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")
        r, c = self._parse_move(move)
        sim_grid = copy.deepcopy(self.grid)
        self._toggle(sim_grid, r, c)
        sim_lit = sum(cell for row in sim_grid for cell in row)
        sim_score = 25 - sim_lit
        old_score = self._score()
        reward_delta = sim_score - old_score

        sim_status = "In progress"
        if sim_score == 25:
            sim_status = "You win! All lights are off."
        elif self.move_count + 1 >= self.step_budget:
            sim_status = "Game over. Step budget reached."

        resulting_state = {
            "game": self.game_id,
            "grid": sim_grid,
            "score": sim_score,
            "move_count": self.move_count + 1,
            "status": sim_status
        }
        return {
            "resulting_state": resulting_state,
            "reward_delta": reward_delta
        }

    def rank_preview(self, preview):
        return preview["reward_delta"]
