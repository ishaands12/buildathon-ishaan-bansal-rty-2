from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 80

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.width = 6
        self.height = 6
        self.snake = [[2, 2], [2, 1]]
        self.score = 0
        self.move_count = 0
        self.game_over = False
        self.apple = [2, 4]
        self._spawn_apple()

    def _spawn_apple(self):
        empty = []
        for r in range(self.height):
            for c in range(self.width):
                if [r, c] not in self.snake:
                    empty.append([r, c])
        if empty:
            self.apple = self.rng.choice(empty)

    def get_state(self):
        grid = [["" for _ in range(self.width)] for _ in range(self.height)]
        for r, c in self.snake[1:]:
            grid[r][c] = "S"
        if self.snake:
            grid[self.snake[0][0]][self.snake[0][1]] = "H"
        grid[self.apple[0]][self.apple[1]] = "A"
        
        status = "Game over." if self.game_over else "Game in progress."
        return {
            "game": self.game_id,
            "grid": grid,
            "score": self.score,
            "move_count": self.move_count,
            "status": status
        }

    def legal_moves(self):
        if self.game_over or self.move_count >= self.step_budget:
            return []
        
        head = self.snake[0]
        dirs = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}
        legal = []
        for m, (dr, dc) in dirs.items():
            nr, nc = head[0] + dr, head[1] + dc
            if 0 <= nr < self.height and 0 <= nc < self.width:
                if [nr, nc] not in self.snake[:-1]:
                    legal.append(m)
        return legal

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        
        old_score = self.score
        dirs = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}
        dr, dc = dirs[move]
        head = self.snake[0]
        new_head = [head[0] + dr, head[1] + dc]

        self.snake.insert(0, new_head)
        if new_head == self.apple:
            self.score += 5
            self._spawn_apple()
        else:
            self.snake.pop()

        self.move_count += 1
        if self.move_count >= self.step_budget or not self.legal_moves():
            self.game_over = True

        return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        sim = copy.deepcopy(self)
        res = sim.apply_move(move)
        return {"resulting_state": res["new_state"], "reward_delta": res["reward_delta"]}

    def rank_preview(self, preview):
        st = preview["resulting_state"]
        if "over" in st["status"].lower():
            return -1000.0
        return float(st["score"])
