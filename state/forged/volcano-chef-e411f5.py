from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 40

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.grid_size = 6
        self.grid = [["." for _ in range(self.grid_size)] for _ in range(self.grid_size)]
        self.chef_r = 5
        self.chef_c = self.rng.randrange(self.grid_size)
        self.score = 0
        self.move_count = 0
        self.status = "Chef is collecting chili peppers on cooling lava rock."
        self.lowest_row = self.grid_size - 1
        self.spawn_initial_peppers()
        self.update_grid()

    def spawn_initial_peppers(self):
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if (r, c) != (self.chef_r, self.chef_c) and self.rng.random() < 0.35:
                    self.grid[r][c] = "*"

    def update_grid(self):
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if r > self.lowest_row:
                    self.grid[r][c] = "~"
        if 0 <= self.chef_r < self.grid_size and 0 <= self.chef_c < self.grid_size:
            if self.chef_r > self.lowest_row:
                self.status = "Chef fell into the rising lava!"
            else:
                self.grid[self.chef_r][self.chef_c] = "C"

    def get_state(self):
        self.update_grid()
        pub_grid = copy.deepcopy(self.grid)
        return {
            "game": self.game_id,
            "grid": pub_grid,
            "score": self.score,
            "move_count": self.move_count,
            "status": self.status
        }

    def legal_moves(self):
        if self.move_count >= self.step_budget or self.chef_r > self.lowest_row or "fell" in self.status:
            return []
        moves = []
        dr = {"UP": -1, "DOWN": 1, "LEFT": 0, "RIGHT": 0}
        dc = {"UP": 0, "DOWN": 0, "LEFT": -1, "RIGHT": 1}
        for m in ["UP", "DOWN", "LEFT", "RIGHT"]:
            nr = self.chef_r + dr[m]
            nc = self.chef_c + dc[m]
            if 0 <= nr <= self.lowest_row and 0 <= nc < self.grid_size:
                moves.append(m)
        return moves

    def _execute_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        
        old_score = self.score
        dr = {"UP": -1, "DOWN": 1, "LEFT": 0, "RIGHT": 0}
        dc = {"UP": 0, "DOWN": 0, "LEFT": -1, "RIGHT": 1}
        
        self.grid[self.chef_r][self.chef_c] = "."
        self.chef_r += dr[move]
        self.chef_c += dc[move]
        
        if self.grid[self.chef_r][self.chef_c] == "*":
            self.score += 10
            self.status = "Chef grabbed a chili pepper!"
        else:
            self.status = "Chef hopped."

        self.move_count += 1

        if self.move_count % 4 == 0 and self.lowest_row > 0:
            for c in range(self.grid_size):
                self.grid[self.lowest_row][c] = "~"
            self.lowest_row -= 1
            self.status = "Lava rises! A row was swallowed."

        if self.chef_r > self.lowest_row:
            self.status = "Chef was swallowed by the rising lava!"
        else:
            empty_spots = [(r, c) for r in range(self.lowest_row + 1) for c in range(self.grid_size) if self.grid[r][c] == "."]
            if empty_spots and self.rng.random() < 0.6:
                pr, pc = self.rng.choice(empty_spots)
                self.grid[pr][pc] = "*"

        self.update_grid()
        return self.score - old_score

    def apply_move(self, move):
        reward_delta = self._execute_move(move)
        return {"ok": True, "new_state": self.get_state(), "reward_delta": reward_delta}

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        dummy = copy.deepcopy(self)
        reward_delta = dummy._execute_move(move)
        return {"resulting_state": dummy.get_state(), "reward_delta": reward_delta}

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        if "swallowed" in state["status"] or "fell" in state["status"]:
            return -1000.0
        return float(preview["reward_delta"]) + float(state["score"]) * 0.1
