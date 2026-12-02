from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 120

    def __init__(self, seed=0):
        self.game_id = "mini_2048"
        self.rnd = random.Random(seed)
        self.grid = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
        self.score = 0
        self.move_count = 0
        self.status = "Playing"
        self._spawn_tile()
        self._spawn_tile()

    def _spawn_tile(self):
        empty = [(r, c) for r in range(3) for c in range(3) if self.grid[r][c] == 0]
        if empty:
            r, c = self.rnd.choice(empty)
            self.grid[r][c] = 2

    def get_state(self):
        return {
            "game": self.game_id,
            "grid": [[str(v) if v > 0 else "" for v in row] for row in self.grid],
            "score": self.score,
            "move_count": self.move_count,
            "status": self.status
        }

    def _slide_row_left(self, row):
        new_row = [v for v in row if v != 0]
        merged_row = []
        skip = False
        row_score = 0
        i = 0
        while i < len(new_row):
            if i + 1 < len(new_row) and new_row[i] == new_row[i+1]:
                val = new_row[i] * 2
                merged_row.append(val)
                row_score += val
                i += 2
            else:
                merged_row.append(new_row[i])
                i += 1
        merged_row += [0] * (3 - len(merged_row))
        return merged_row, row_score

    def _transform(self, direction):
        g = copy.deepcopy(self.grid)
        if direction == "right":
            g = [r[::-1] for r in g]
        elif direction == "up":
            g = [list(x) for x in zip(*g)]
        elif direction == "down":
            g = [list(x) for x in zip(*g[::-1])]
        return g

    def _untransform(self, g, direction):
        if direction == "right":
            g = [r[::-1] for r in g]
        elif direction == "up":
            g = [list(x) for x in zip(*g)]
        elif direction == "down":
            g = [list(x) for x in zip(*g)]
            g = g[::-1]
        return g

    def _check_move(self, direction):
        g_trans = self._transform(direction)
        changed = False
        sim_score = 0
        new_g = []
        for row in g_trans:
            slided, r_score = self._slide_row_left(row)
            new_g.append(slided)
            sim_score += r_score
            if slided != row:
                changed = True
        new_g = self._untransform(new_g, direction)
        return changed, new_g, sim_score

    def legal_moves(self):
        if self.status != "Playing" or self.move_count >= self.step_budget:
            return []
        moves = []
        for m in ["up", "down", "left", "right"]:
            changed, _, _ = self._check_move(m)
            if changed:
                moves.append(m)
        if not moves:
            self.status = "Game Over"
        return moves

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")
        old_score = self.score
        _, new_grid, r_score = self._check_move(move)
        self.grid = new_grid
        self.score += r_score
        self.move_count += 1
        self._spawn_tile()
        if not self.legal_moves():
            self.status = "Game Over"
        return {
            "ok": True,
            "new_state": self.get_state(),
            "reward_delta": self.score - old_score
        }

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")
        sim_game = copy.deepcopy(self)
        res = sim_game.apply_move(move)
        return {
            "resulting_state": res["new_state"],
            "reward_delta": res["reward_delta"]
        }

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        grid = [[int(v) if v != "" else 0 for v in row] for row in state["grid"]]
        max_val = max(max(row) for row in grid)
        empty_count = sum(1 for row in grid for v in row if v == 0)
        corner_bonus = grid[0][0] == max_val or grid[0][2] == max_val or grid[2][0] == max_val or grid[2][2] == max_val
        return preview["reward_delta"] * 2 + empty_count * 10 + (max_val if corner_bonus else 0)
